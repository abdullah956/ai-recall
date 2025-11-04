from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema
from django.shortcuts import get_object_or_404
import logging

from recall.models import MeetingBot
from .models import MeetingSummary
from .services import LLMSummaryService
from .serializers import (
    MeetingSummarySerializer, 
    MeetingSummaryCreateSerializer,
    MeetingSummaryResponseSerializer
)

logger = logging.getLogger(__name__)

@extend_schema(
    operation_id="create_meeting_summary",
    description="Generate LLM-powered summary for a meeting",
    request=MeetingSummaryCreateSerializer,
    responses={200: MeetingSummaryResponseSerializer}
)
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_meeting_summary(request):
    """Generate LLM summary for a meeting"""
    try:
        serializer = MeetingSummaryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        bot_id = serializer.validated_data['bot_id']
        force_regenerate = serializer.validated_data.get('force_regenerate', False)
        
        # Get the meeting bot
        bot = get_object_or_404(MeetingBot, recall_bot_id=bot_id, user=request.user)
        
        # Check if summary already exists
        if hasattr(bot, 'llm_summary') and bot.llm_summary and not force_regenerate:
            logger.info(f"📋 Returning existing summary for bot {bot_id}")
            response_serializer = MeetingSummaryResponseSerializer(bot.llm_summary.get_formatted_summary())
            return Response(response_serializer.data, status=status.HTTP_200_OK)
        
        # Check if transcript exists
        if not hasattr(bot, 'transcript') or not bot.transcript:
            return Response({
                'error': 'No transcript available for this meeting',
                'bot_id': bot_id
            }, status=status.HTTP_400_BAD_REQUEST)
        
        transcript = bot.transcript
        if not transcript.transcript_text or len(transcript.transcript_text.strip()) < 10:
            return Response({
                'error': 'Transcript text is too short or empty',
                'bot_id': bot_id
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Generate LLM summary
        logger.info(f"🧠 Generating LLM summary for bot {bot_id}")
        llm_service = LLMSummaryService()
        summary = llm_service.create_meeting_summary(bot, transcript.transcript_text)
        
        if summary.is_processed:
            response_data = summary.get_formatted_summary()
            response_serializer = MeetingSummaryResponseSerializer(response_data)
            return Response(response_serializer.data, status=status.HTTP_200_OK)
        else:
            return Response({
                'error': 'Failed to generate summary',
                'details': summary.processing_error,
                'bot_id': bot_id
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            
    except Exception as e:
        logger.error(f"❌ Error in create_meeting_summary: {str(e)}")
        return Response({
            'error': 'Internal server error',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@extend_schema(
    operation_id="get_meeting_summary",
    description="Get existing LLM summary for a meeting",
    responses={200: MeetingSummaryResponseSerializer}
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_meeting_summary(request, bot_id):
    """Get existing LLM summary for a meeting"""
    try:
        bot = get_object_or_404(MeetingBot, recall_bot_id=bot_id, user=request.user)
        
        if hasattr(bot, 'llm_summary') and bot.llm_summary:
            response_data = bot.llm_summary.get_formatted_summary()
            response_serializer = MeetingSummaryResponseSerializer(response_data)
            return Response(response_serializer.data, status=status.HTTP_200_OK)
        else:
            return Response({
                'error': 'No summary available for this meeting',
                'bot_id': bot_id,
                'suggestion': 'Use POST /api/v1/llm-summary/create/ to generate a summary'
            }, status=status.HTTP_404_NOT_FOUND)
            
    except Exception as e:
        logger.error(f"❌ Error in get_meeting_summary: {str(e)}")
        return Response({
            'error': 'Internal server error',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@extend_schema(
    operation_id="list_meeting_summaries",
    description="List all meeting summaries for the authenticated user",
    responses={200: MeetingSummarySerializer(many=True)}
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def list_meeting_summaries(request):
    """List all meeting summaries for the user"""
    try:
        summaries = MeetingSummary.objects.filter(
            bot__user=request.user,
            is_processed=True
        ).order_by('-created_at')
        
        serializer = MeetingSummarySerializer(summaries, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"❌ Error in list_meeting_summaries: {str(e)}")
        return Response({
            'error': 'Internal server error',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@extend_schema(
    operation_id="get_meeting_analytics",
    description="Get analytics and detailed analysis for a meeting",
    responses={200: MeetingSummarySerializer}
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_meeting_analytics(request, bot_id):
    """Get detailed analytics for a meeting"""
    try:
        bot = get_object_or_404(MeetingBot, recall_bot_id=bot_id, user=request.user)
        
        if hasattr(bot, 'llm_summary') and bot.llm_summary:
            serializer = MeetingSummarySerializer(bot.llm_summary)
            return Response(serializer.data, status=status.HTTP_200_OK)
        else:
            return Response({
                'error': 'No analytics available for this meeting',
                'bot_id': bot_id,
                'suggestion': 'Generate a summary first to get analytics'
            }, status=status.HTTP_404_NOT_FOUND)
            
    except Exception as e:
        logger.error(f"❌ Error in get_meeting_analytics: {str(e)}")
        return Response({
            'error': 'Internal server error',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)