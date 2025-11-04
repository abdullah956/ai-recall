"""
LLM Service for Meeting Summarization using OpenAI
"""
import os
import json
import time
import logging
from typing import Dict, List, Any, Optional
from openai import OpenAI
from django.conf import settings
from django.utils import timezone
from .models import MeetingSummary

logger = logging.getLogger(__name__)

class LLMSummaryService:
    """Service for LLM-powered meeting analysis and summarization"""
    
    def __init__(self):
        self.client = OpenAI(
            api_key=settings.OPENAI_API_KEY
        )
        self.model = "gpt-4o-mini"  # Cost-effective model
        
    def create_meeting_summary(self, meeting_bot, transcript_text: str) -> MeetingSummary:
        """
        Create a complete LLM summary for a meeting bot
        
        Args:
            meeting_bot: MeetingBot instance
            transcript_text: Full transcript text
            
        Returns:
            MeetingSummary instance with all analysis
        """
        try:
            logger.info(f"🧠 Creating LLM summary for meeting: {meeting_bot.meeting_title}")
            start_time = time.time()
            
            # Convert JSON transcript to readable text if needed
            processed_transcript = self._convert_json_transcript_to_text(transcript_text)
            
            # Extract participant names from transcript data
            participant_names = self._extract_participant_names(meeting_bot)
            
            # Generate structured summary
            summary_data = self._generate_structured_summary(
                bot_id=meeting_bot.recall_bot_id,
                meeting_title=meeting_bot.meeting_title,
                meeting_url=meeting_bot.meeting_url,
                transcript_text=processed_transcript,
                participant_names=participant_names
            )
            
            # Generate detailed analysis
            analysis_data = self._generate_detailed_analysis(processed_transcript)
            
            processing_time = time.time() - start_time
            
            # Create or update MeetingSummary with comprehensive data
            summary, created = MeetingSummary.objects.update_or_create(
                bot=meeting_bot,
                defaults={
                    'summary_data': summary_data,
                    'meeting_title': summary_data.get('meeting_title', meeting_bot.meeting_title),
                    'meeting_url': summary_data.get('meeting_url', meeting_bot.meeting_url),
                    'summary_text': summary_data.get('executive_summary', summary_data.get('summary', '')),
                    'participants': summary_data.get('participants_name', participant_names),
                    'key_topics': summary_data.get('key_topics', []),
                    'action_items': summary_data.get('action_items', []),
                    'decisions_made': summary_data.get('decisions_made', []),
                    'questions_raised': summary_data.get('questions_raised', []),
                    'sentiment': summary_data.get('sentiment', 'neutral'),
                    'meeting_type': summary_data.get('meeting_type', 'discussion'),
                    'llm_model_used': self.model,
                    'processing_time_seconds': processing_time,
                    'is_processed': True,
                    'processing_error': ''
                }
            )
            
            action = "Created" if created else "Updated"
            logger.info(f"✅ {action} LLM summary for {meeting_bot.meeting_title} in {processing_time:.2f}s")
            return summary
            
        except Exception as e:
            logger.error(f"❌ Error creating LLM summary: {str(e)}")
            
            # Create error summary
            summary, created = MeetingSummary.objects.update_or_create(
                bot=meeting_bot,
                defaults={
                    'summary_data': {
                        "bot_id": meeting_bot.recall_bot_id,
                        "meeting_title": meeting_bot.meeting_title,
                        "meeting_url": meeting_bot.meeting_url,
                        "summary": f"Summary generation failed: {str(e)}",
                        "participants_name": []
                    },
                    'meeting_title': meeting_bot.meeting_title,
                    'meeting_url': meeting_bot.meeting_url,
                    'summary_text': f"Summary generation failed: {str(e)}",
                    'participants': [],
                    'is_processed': False,
                    'processing_error': str(e)
                }
            )
            return summary
    
    def _generate_structured_summary(self, bot_id: str, meeting_title: str, meeting_url: str, 
                                   transcript_text: str, participant_names: List[str]) -> Dict[str, Any]:
        """Generate comprehensive meeting summary using detailed prompt"""
        
        # Build the comprehensive prompt using string concatenation to avoid f-string issues
        prompt = """
Read the following meeting transcript and provide a detailed summary. The purpose of this summary is to create a logged entry for future reference.

Here is how to prepare an excellent summary:

-Outline the most important topics discussed. You should define importance and relevance by things that relate to the business, marketing strategy, tactical planning, learnings, insights, nuances.

-If any hard numbers / data points were discussed, pull those out into their own section and add light commentary for context.

-Be sure to include exactly who proposed certain topics, made specific points, and made specific decisions.

-For the most important topics, at your discretion, pull direct quotes that can be referenced in the future so that the exact speech can be referenced. Be sure to include the speaker.

-Do not embellish summaries with your own commentary—use the same vernacular, verbiage, names and titles as the meeting participants so nothing gets confused upon reference.

-Finally, add a string of metadata that includes keywords and phrases that can be used later for retrieval.

Please analyze the following meeting transcript and create a JSON summary with this EXACT structure:

{
  "bot_id": \"""" + bot_id + """\",
  "meeting_title": \"""" + meeting_title + """\",
  "meeting_url": \"""" + meeting_url + """\",
  "executive_summary": "2-3 sentence executive summary of the meeting",
  "key_topics": ["Topic 1", "Topic 2", "Topic 3"],
  "data_points": [
    {"metric": "value", "context": "explanation"},
    {"metric": "value", "context": "explanation"}
  ],
  "speaker_contributions": [
    {"speaker": "Name", "contributions": ["point 1", "point 2"]},
    {"speaker": "Name", "contributions": ["point 1", "point 2"]}
  ],
  "direct_quotes": [
    {"quote": "exact quote", "speaker": "Speaker Name", "context": "when/why said"},
    {"quote": "exact quote", "speaker": "Speaker Name", "context": "when/why said"}
  ],
  "decisions_made": [
    {"decision": "what was decided", "decision_maker": "who decided", "context": "when/why"},
    {"decision": "what was decided", "decision_maker": "who decided", "context": "when/why"}
  ],
  "action_items": [
    {"action": "what needs to be done", "assigned_to": "who is responsible", "due_date": "when due"},
    {"action": "what needs to be done", "assigned_to": "who is responsible", "due_date": "when due"}
  ],
  "metadata_keywords": ["keyword1", "keyword2", "keyword3", "keyword4", "keyword5"],
  "participants_name": """ + json.dumps(participant_names) + """,
  "meeting_type": "type of meeting (business, casual, creative, etc.)",
  "sentiment": "overall sentiment (positive, negative, neutral, mixed)",
  "key_insights": ["insight 1", "insight 2", "insight 3"],
  "next_steps": ["step 1", "step 2", "step 3"]
}

Meeting Transcript:
""" + transcript_text + """

CRITICAL INSTRUCTIONS:
1. Read the ENTIRE transcript carefully - don't focus only on the beginning
2. Extract ALL important topics, decisions, and action items
3. Include direct quotes with speaker attribution for key points
4. Identify all speakers and their contributions
5. Extract any numbers, metrics, or data points mentioned
6. Use the exact language and terminology from the transcript
7. Don't make assumptions - only summarize what was actually said
8. Include metadata keywords for future searchability
9. Be comprehensive but accurate

Return ONLY the JSON object, no additional text:
"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a professional meeting summarization assistant. Always respond with valid JSON only."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                max_tokens=2000,
                temperature=0.3,
                response_format={"type": "json_object"}
            )
            
            summary_text = response.choices[0].message.content.strip()
            summary_data = json.loads(summary_text)
            
            logger.info(f"✅ Generated comprehensive summary: {len(summary_data.get('executive_summary', ''))} chars")
            return summary_data
            
        except Exception as e:
            logger.error(f"❌ Error generating structured summary: {e}")
            return {
                "bot_id": bot_id,
                "meeting_title": meeting_title,
                "meeting_url": meeting_url,
                "summary": f"Meeting discussion with {len(participant_names)} participants. Summary generation failed.",
                "participants_name": participant_names
            }
    
    def _generate_detailed_analysis(self, transcript_text: str) -> Dict[str, Any]:
        """Generate detailed content analysis"""
        
        prompt = f"""
Analyze the following transcript and extract key information in JSON format based on ACTUAL content:

{{
  "key_topics": ["topic1", "topic2", "topic3"],
  "action_items": [
    {{"task": "description", "assignee": "person or unknown", "priority": "high/medium/low"}},
    {{"task": "description", "assignee": "person or unknown", "priority": "high/medium/low"}}
  ],
  "decisions_made": ["decision1", "decision2"],
  "questions_raised": ["question1", "question2"],
  "sentiment": "positive/neutral/negative",
  "meeting_type": "business/casual/storytelling/creative/social/training/presentation/other"
}}

Transcript:
{transcript_text}

IMPORTANT INSTRUCTIONS:
- ONLY extract topics that were ACTUALLY discussed - don't invent business topics
- If this is storytelling/creative content, reflect that in key_topics and meeting_type
- If no clear action items exist, return empty array - don't make them up
- If no decisions were made, return empty array
- Questions should be explicitly asked questions, not implied ones
- Sentiment should reflect the actual tone (creative content is often positive)
- Meeting types can include: storytelling, creative, casual, social - not just business types
- If multiple languages are present, extract topics from the main content language



Return ONLY the JSON object:
"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system", 
                        "content": "You are a meeting analysis assistant. Always respond with valid JSON only."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                max_tokens=500,
                temperature=0.3,
                response_format={"type": "json_object"}
            )
            
            analysis_text = response.choices[0].message.content.strip()
            analysis_data = json.loads(analysis_text)
            
            logger.info("✅ Generated detailed analysis")
            return analysis_data
            
        except Exception as e:
            logger.error(f"❌ Error in detailed analysis: {str(e)}")
            return {
                "key_topics": ["General discussion"],
                "action_items": [],
                "decisions_made": [],
                "questions_raised": [],
                "sentiment": "neutral",
                "meeting_type": "discussion"
            }
    
    def _convert_json_transcript_to_text(self, transcript_text: str) -> str:
        """Convert JSON transcript format to readable text"""
        try:
            # Try to parse as JSON
            transcript_data = json.loads(transcript_text)
            
            # Extract text from word-level data
            full_text = ""
            current_speaker = None
            
            for segment in transcript_data:
                if isinstance(segment, dict) and 'participant' in segment and 'words' in segment:
                    participant = segment['participant']
                    words = segment['words']
                    
                    # Get speaker name
                    speaker_name = participant.get('name', 'Unknown')
                    
                    # Extract words and create readable text
                    segment_text = ""
                    for word_data in words:
                        if isinstance(word_data, dict) and 'text' in word_data:
                            segment_text += word_data['text'] + " "
                    
                    # Add speaker attribution if speaker changed
                    if current_speaker != speaker_name:
                        if full_text:  # Not the first segment
                            full_text += f"\n\n{speaker_name}: {segment_text.strip()}"
                        else:  # First segment
                            full_text = f"{speaker_name}: {segment_text.strip()}"
                        current_speaker = speaker_name
                    else:
                        # Same speaker, just add the text
                        full_text += segment_text.strip()
            
            logger.info(f"✅ Converted JSON transcript to text: {len(full_text)} characters")
            return full_text.strip()
            
        except json.JSONDecodeError:
            # Not JSON format, return as-is
            logger.info("Transcript is not JSON format, using as plain text")
            return transcript_text
        except Exception as e:
            logger.error(f"Error converting JSON transcript: {e}")
            # Fallback to original text
            return transcript_text

    def _extract_participant_names(self, meeting_bot) -> List[str]:
        """Extract participant names from meeting bot's transcript data"""
        try:
            if hasattr(meeting_bot, 'transcript') and meeting_bot.transcript:
                transcript_data = meeting_bot.transcript.transcript_data
                
                if isinstance(transcript_data, list):
                    participants = set()
                    for item in transcript_data:
                        if isinstance(item, dict) and 'participant' in item:
                            participant_info = item['participant']
                            if isinstance(participant_info, dict):
                                name = participant_info.get('name', 'Unknown')
                                if name and name != 'Unknown':
                                    participants.add(name)
                    
                    participant_list = list(participants)
                    logger.info(f"👥 Extracted {len(participant_list)} participants: {participant_list}")
                    return participant_list
            
            logger.info("👥 No participants found, using default")
            return ["Unknown Participant"]
            
        except Exception as e:
            logger.error(f"❌ Error extracting participants: {str(e)}")
            return ["Unknown Participant"]
    
    def get_summary_by_bot_id(self, bot_id: str) -> Optional[Dict[str, Any]]:
        """Get formatted summary by bot ID"""
        try:
            from recall.models import MeetingBot
            bot = MeetingBot.objects.get(recall_bot_id=bot_id)
            
            if hasattr(bot, 'llm_summary') and bot.llm_summary:
                return bot.llm_summary.get_formatted_summary()
            
            return None
            
        except Exception as e:
            logger.error(f"❌ Error getting summary for bot {bot_id}: {e}")
            return None
