"""
Slack Huddle LLM Service
Specialized service for generating AI summaries of Slack huddles with participant analysis
"""
import os
import json
import time
import re
import logging
from typing import Dict, List, Any, Optional
from openai import OpenAI
from django.utils import timezone
from .huddle_summary_models import SlackHuddleSummary, SlackHuddleInsight

logger = logging.getLogger(__name__)


class SlackHuddleLLMService:
    """Specialized LLM service for Slack huddle analysis"""
    
    def __init__(self):
        from django.conf import settings
        self.client = OpenAI(api_key=settings.OPENAI_API_KEY)
        self.model = "gpt-4o"  # More capable model for detailed analysis
    
    def create_huddle_summary(self, meeting_bot, transcript_text: str) -> SlackHuddleSummary:
        """
        Create a comprehensive LLM summary specifically for Slack huddles
        
        Args:
            meeting_bot: MeetingBot instance
            transcript_text: Raw transcript text with participant data
            
        Returns:
            SlackHuddleSummary instance
        """
        start_time = time.time()
        logger.info(f"🤖 Creating Slack huddle summary for: {meeting_bot.meeting_title}")
        
        # Validate transcript
        if not transcript_text or len(transcript_text.strip()) < 10:
            logger.warning(f"⚠️ Empty or too short transcript for bot {meeting_bot.recall_bot_id}")
            return self._create_empty_summary(meeting_bot, "No transcript available or transcript too short")
        
        try:
            # Extract participants from transcript
            participants = self._extract_participants(transcript_text)
            logger.info(f"👥 Extracted {len(participants)} participants")
            
            # Detect languages
            languages = self._detect_languages(transcript_text)
            logger.info(f"🗣️ Detected languages: {languages}")
            
            # Generate structured summary
            summary_data = self._generate_structured_summary(transcript_text, participants)
            logger.info(f"📋 Generated structured summary: {len(summary_data.get('summary', ''))} chars")
            
            # Calculate processing time
            processing_time = time.time() - start_time
            
            # Extract workspace and channel information
            workspace_info = self._extract_workspace_info(transcript_text, participants)
            
            # Create or update the summary record
            huddle_summary, created = SlackHuddleSummary.objects.get_or_create(
                huddle_bot=meeting_bot,
                defaults={
                    'workspace_id': workspace_info.get('workspace_id', ''),
                    'workspace_name': workspace_info.get('workspace_name', ''),
                    'channel_id': workspace_info.get('channel_id', ''),
                    'channel_name': workspace_info.get('channel_name', 'Huddle'),
                    'huddle_id': workspace_info.get('huddle_id', ''),
                    'summary_text': summary_data.get('summary', ''),
                    'huddle_type': summary_data.get('huddle_type', 'other'),
                    'participants': participants,
                    'participant_count': len(participants),
                    'key_topics': summary_data.get('key_topics', []),
                    'detailed_topics': summary_data.get('detailed_topics', []),
                    'conversation_flow': summary_data.get('conversation_flow', ''),
                    'key_discussions': summary_data.get('key_discussions', []),
                    'outcomes': summary_data.get('outcomes', []),
                    'action_items': summary_data.get('action_items', []),
                    'decisions_made': summary_data.get('decisions_made', []),
                    'questions_raised': summary_data.get('questions_raised', []),
                    'technical_issues': summary_data.get('technical_issues', []),
                    'conversation_end': summary_data.get('conversation_end', ''),
                    'huddle_duration_minutes': self._calculate_duration(transcript_text),
                    'dominant_language': languages[0] if languages else 'en',
                    'languages_detected': languages,
                    'overall_sentiment': summary_data.get('sentiment', 'neutral'),
                    'engagement_level': summary_data.get('engagement', 'medium'),
                    'is_processed': True,
                    'processing_time_seconds': processing_time,
                    'llm_model_used': self.model
                }
            )
            
            # Generate additional insights
            self._generate_insights(huddle_summary, transcript_text, summary_data)
            
            logger.info(f"✅ Created Slack huddle summary for {meeting_bot.meeting_title} in {processing_time:.2f}s")
            return huddle_summary
            
        except Exception as e:
            logger.error(f"❌ Error creating huddle summary: {str(e)}")
            
            # Create error record
            huddle_summary, created = SlackHuddleSummary.objects.get_or_create(
                huddle_bot=meeting_bot,
                defaults={
                    'summary_text': "Error occurred during summary generation",
                    'is_processed': False,
                    'processing_error': str(e),
                    'processing_time_seconds': time.time() - start_time,
                    'llm_model_used': self.model
                }
            )
            return huddle_summary
    
    def _create_empty_summary(self, meeting_bot, reason: str) -> SlackHuddleSummary:
        """
        Create an empty summary when transcript is not available
        
        Args:
            meeting_bot: MeetingBot instance
            reason: Reason why transcript is empty
            
        Returns:
            SlackHuddleSummary instance with default values
        """
        logger.info(f"📝 Creating empty summary for bot {meeting_bot.recall_bot_id}: {reason}")
        
        summary, created = SlackHuddleSummary.objects.get_or_create(
            huddle_bot=meeting_bot,
            defaults={
                'summary_text': reason,
                'huddle_type': "other",
                'detailed_topics': [],
                'conversation_flow': "No conversation data available",
                'key_discussions': [],
                'outcomes': [],
                'action_items': [],
                'decisions_made': [],
                'questions_raised': [],
                'technical_issues': [],
                'conversation_end': "No conversation data available",
                'participants': [],
                'languages_detected': [],
                'key_topics': [],
                'overall_sentiment': "neutral",
                'engagement_level': "low",
                'processing_time_seconds': 0.0,
                'llm_model_used': self.model
            }
        )
        
        logger.info(f"✅ Created empty summary for bot {meeting_bot.recall_bot_id}")
        return summary
    
    def _extract_participants(self, transcript_text: str) -> List[Dict]:
        """Extract participant information from transcript"""
        participants = {}
        
        try:
            # Parse JSON transcript format
            if transcript_text.startswith('[{'):
                transcript_data = json.loads(transcript_text)
                
                for segment in transcript_data:
                    if isinstance(segment, dict) and 'participant' in segment:
                        participant_info = segment['participant']
                        participant_name = participant_info.get('name', 'Unknown')
                        participant_id = participant_info.get('id', participant_name)
                        
                        if participant_id not in participants:
                            participants[participant_id] = {
                                'id': participant_id,
                                'name': participant_name,
                                'email': participant_info.get('email') or None,  # Optional field
                                'slack_user_id': participant_info.get('extra_data', {}).get('slack', {}).get('user_id', ''),
                                'speaking_time_seconds': 0,
                                'word_count': 0,
                                'segments': 0
                            }
                        
                        # Calculate speaking time from words
                        words = segment.get('words', [])
                        if words:
                            participants[participant_id]['segments'] += 1
                            participants[participant_id]['word_count'] += len(words)
                            
                            # Calculate speaking time from first and last word timestamps
                            first_word = words[0]
                            last_word = words[-1]
                            
                            start_time = first_word.get('start_timestamp', {}).get('relative', 0)
                            end_time = last_word.get('end_timestamp', {}).get('relative', 0)
                            
                            segment_duration = max(0, end_time - start_time)
                            participants[participant_id]['speaking_time_seconds'] += segment_duration
            
            return list(participants.values())
            
        except Exception as e:
            logger.error(f"Error extracting participants: {str(e)}")
            # Fallback: try to extract from simple text format
            return self._extract_participants_simple(transcript_text)
    
    def _extract_participants_simple(self, transcript_text: str) -> List[Dict]:
        """Fallback method to extract participants from simple text format"""
        participants = {}
        
        # Look for speaker patterns like "[timestamp] Speaker Name: text"
        speaker_pattern = r'\\[(\\d+:\\d+)\\]\\s*([^:]+):\\s*(.+)'
        matches = re.findall(speaker_pattern, transcript_text)
        
        for timestamp, speaker, text in matches:
            if speaker not in participants:
                participants[speaker] = {
                'id': speaker,
                'name': speaker.strip(),
                'email': None,  # Optional field
                'slack_user_id': '',
                'speaking_time_seconds': 0,
                'word_count': 0,
                'segments': 0
            }
            
            participants[speaker]['segments'] += 1
            participants[speaker]['word_count'] += len(text.split())
            # Rough estimate: 2 words per second
            participants[speaker]['speaking_time_seconds'] += len(text.split()) * 0.5
        
        return list(participants.values())
    
    def _detect_languages(self, transcript_text: str) -> List[str]:
        """Detect languages present in the transcript"""
        # Simple heuristic-based language detection
        languages = set(['en'])  # Default to English
        
        # Hindi indicators
        hindi_patterns = [
            r'[\\u0900-\\u097F]',  # Devanagari script
            r'\\b(है|हैं|का|की|के|में|से|को|पर|और|या|कि|तो|भी|नहीं|हा|ही|वो|ये|इस|उस)\\b'
        ]
        
        # Urdu indicators  
        urdu_patterns = [
            r'[\\u0600-\\u06FF]',  # Arabic script
            r'\\b(کہ|کے|میں|سے|پر|اور|یا|ہے|ہیں|کا|کی|نہیں|تو|بھی|یہ|وہ|اس)\\b'
        ]
        
        for pattern in hindi_patterns:
            if re.search(pattern, transcript_text):
                languages.add('hi')
                break
        
        for pattern in urdu_patterns:
            if re.search(pattern, transcript_text):
                languages.add('ur')
                break
        
        return list(languages)
    
    def _calculate_duration(self, transcript_text: str) -> Optional[float]:
        """Calculate huddle duration from transcript"""
        try:
            if transcript_text.startswith('[{'):
                transcript_data = json.loads(transcript_text)
                
                max_timestamp = 0
                for segment in transcript_data:
                    if isinstance(segment, dict) and 'words' in segment:
                        words = segment['words']
                        for word in words:
                            end_time = word.get('end_timestamp', {}).get('relative', 0)
                            max_timestamp = max(max_timestamp, end_time)
                
                return max_timestamp / 60.0  # Convert to minutes
        except:
            pass
        
        return None
    
    def _generate_structured_summary(self, transcript_text: str, participants: List[Dict]) -> Dict:
        """Generate structured summary using LLM"""
        
        # Prepare participant context
        participant_context = ""
        if participants:
            participant_context = "\\n\\nParticipants:\\n"
            for p in participants:
                speaking_time = p.get('speaking_time_seconds', 0)
                participant_context += f"- {p['name']}: {speaking_time:.1f}s speaking time, {p.get('word_count', 0)} words\\n"
        
        # Create enhanced prompt for detailed huddle analysis
        prompt = f"""
Analyze this Slack huddle transcript in DETAIL and provide a comprehensive summary. This is an informal conversation between team members.

{participant_context}

Transcript:
{transcript_text[:8000]}...

Please provide a JSON response with:
{{
    "summary": "A detailed 4-5 sentence summary of what was actually discussed, including specific topics and outcomes",
    "huddle_type": "one of: brainstorming, standup, quick_sync, problem_solving, creative, decision_making, informal, other",
    "detailed_topics": ["specific topics discussed with context", "technical issues mentioned", "problems raised", "solutions proposed"],
    "conversation_flow": "Step-by-step description of how the conversation progressed and what happened",
    "key_discussions": ["detailed description of main discussion points", "specific problems or challenges mentioned", "solutions or ideas proposed"],
    "outcomes": ["what was decided or concluded", "next steps mentioned", "any resolutions reached"],
    "action_items": ["specific", "action", "items", "with", "details"],
    "decisions_made": ["specific decisions made with context"],
    "questions_raised": ["detailed questions asked with context"],
    "technical_issues": ["any technical problems or system issues discussed"],
    "sentiment": "positive, neutral, or negative",
    "engagement": "high, medium, or low",
    "conversation_end": "What happened at the end of the conversation? How did it conclude?"
}}

Focus on:
- DETAILED analysis of what was actually discussed
- Specific topics, problems, and solutions mentioned
- How the conversation progressed from start to finish
- What happened at the end and any conclusions reached
- Technical discussions about systems, processes, or tools
- Multi-language content (English, Hindi, Urdu) - translate key points
- Collaborative problem-solving and decision-making
- Any issues or challenges that were raised
- Next steps or follow-up actions mentioned
"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are an expert at analyzing informal team conversations and Slack huddles. Provide structured, actionable summaries."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=2000
            )
            
            result = response.choices[0].message.content.strip()
            
            # Try to extract JSON from the response
            if result.startswith('```json'):
                result = result.replace('```json', '').replace('```', '').strip()
            elif result.startswith('```'):
                result = result.replace('```', '').strip()
            
            # Try to parse JSON
            try:
                return json.loads(result)
            except json.JSONDecodeError as e:
                logger.error(f"JSON parsing error: {str(e)}")
                logger.error(f"Raw response: {result}")
                
                # Fallback: try to extract basic info from text
                return self._parse_text_fallback(result)
            
        except Exception as e:
            logger.error(f"Error generating structured summary: {str(e)}")
            return {
                "summary": "Error generating summary",
                "huddle_type": "other",
                "key_topics": [],
                "action_items": [],
                "decisions_made": [],
                "questions_raised": [],
                "sentiment": "neutral",
                "engagement": "medium"
            }
    
    def _generate_insights(self, huddle_summary: SlackHuddleSummary, transcript_text: str, summary_data: Dict):
        """Generate additional insights for the huddle"""
        try:
            # Calculate collaboration metrics
            collaboration_score = self._calculate_collaboration_score(huddle_summary.participants)
            
            # Create insights record
            SlackHuddleInsight.objects.create(
                huddle_summary=huddle_summary,
                collaboration_score=collaboration_score,
                idea_generation_count=len([item for item in summary_data.get('key_topics', []) if 'idea' in item.lower()]),
                problem_solving_instances=len([item for item in summary_data.get('action_items', [])]),
                suggested_next_steps=self._generate_next_steps(summary_data),
            )
            
        except Exception as e:
            logger.error(f"Error generating insights: {str(e)}")
    
    def _calculate_collaboration_score(self, participants: List[Dict]) -> float:
        """Calculate collaboration score based on participation balance"""
        if len(participants) < 2:
            return 5.0  # Neutral score for single participant
        
        # Calculate speaking time distribution
        total_time = sum(p.get('speaking_time_seconds', 0) for p in participants)
        if total_time == 0:
            return 5.0
        
        # Calculate how evenly distributed the speaking time is
        speaking_percentages = [p.get('speaking_time_seconds', 0) / total_time for p in participants]
        
        # Higher score for more balanced participation
        # Lower score if one person dominates
        max_percentage = max(speaking_percentages)
        
        if max_percentage > 0.8:  # One person spoke 80%+ of the time
            return 3.0
        elif max_percentage > 0.6:  # One person spoke 60%+ of the time
            return 5.0
        elif max_percentage > 0.4:  # Fairly balanced
            return 7.0
        else:  # Very balanced
            return 9.0
    
    def _generate_next_steps(self, summary_data: Dict) -> List[str]:
        """Generate suggested next steps based on the huddle content"""
        next_steps = []
        
        # Add action items as next steps
        next_steps.extend(summary_data.get('action_items', []))
        
        # Add follow-up suggestions based on questions
        questions = summary_data.get('questions_raised', [])
        for question in questions[:2]:  # Limit to first 2 questions
            next_steps.append(f"Follow up on: {question}")
        
        return next_steps[:5]  # Limit to 5 next steps
    
    def _extract_workspace_info(self, transcript_text: str, participants: List[Dict]) -> Dict:
        """Extract workspace and channel information from transcript and participants"""
        workspace_info = {
            'workspace_id': '',
            'workspace_name': '',
            'channel_id': '',
            'channel_name': 'Huddle',
            'huddle_id': ''
        }
        
        try:
            # Extract workspace ID from participant Slack User ID
            for participant in participants:
                slack_user_id = participant.get('slack_user_id', '')
                if slack_user_id and '-' in slack_user_id:
                    # Format: T02JB2YRJAY-R09H272QKRA-U094KRZ3PK7
                    # Extract workspace ID (first part before first dash)
                    workspace_id = slack_user_id.split('-')[0]
                    workspace_info['workspace_id'] = workspace_id
                    
                    # Try to get workspace name from our database
                    try:
                        from .models import SlackWorkspace
                        workspace = SlackWorkspace.objects.get(team_id=workspace_id)
                        workspace_info['workspace_name'] = workspace.team_name
                    except:
                        workspace_info['workspace_name'] = f'Workspace {workspace_id}'
                    break
            
            # Extract huddle ID and channel ID from meeting title
            # Format: "Slack Huddle R09H272QKRA in C09HMTG4VPS"
            import re
            huddle_pattern = r'R[0-9A-Z]{10}'
            channel_pattern = r'C[0-9A-Z]{10}'
            
            huddle_match = re.search(huddle_pattern, transcript_text)
            channel_match = re.search(channel_pattern, transcript_text)
            
            if huddle_match:
                workspace_info['huddle_id'] = huddle_match.group()
            if channel_match:
                workspace_info['channel_id'] = channel_match.group()
            
            # For huddles, channel is typically "Huddle" or "Direct Message"
            workspace_info['channel_name'] = 'Huddle'
            
        except Exception as e:
            logger.error(f"Error extracting workspace info: {str(e)}")
        
        return workspace_info
    
    def _parse_text_fallback(self, text: str) -> Dict:
        """Fallback method to parse LLM response when JSON parsing fails"""
        logger.info("Using text fallback parsing for LLM response")
        
        # Create a basic summary from the text
        lines = text.split('\n')
        summary_text = text[:200] + "..." if len(text) > 200 else text
        
        # Try to extract key information using simple text parsing
        key_topics = []
        action_items = []
        
        # Look for common patterns
        for line in lines:
            line = line.strip()
            if line.startswith('- ') or line.startswith('• '):
                if any(word in line.lower() for word in ['topic', 'discuss', 'about']):
                    key_topics.append(line[2:])
                elif any(word in line.lower() for word in ['action', 'todo', 'need', 'should']):
                    action_items.append(line[2:])
        
        # Determine huddle type based on content
        huddle_type = 'other'
        text_lower = text.lower()
        if any(word in text_lower for word in ['brainstorm', 'idea', 'creative']):
            huddle_type = 'creative'
        elif any(word in text_lower for word in ['problem', 'issue', 'solve']):
            huddle_type = 'problem_solving'
        elif any(word in text_lower for word in ['standup', 'update', 'status']):
            huddle_type = 'standup'
        elif any(word in text_lower for word in ['sync', 'align', 'coordinate']):
            huddle_type = 'quick_sync'
        
        return {
            "summary": summary_text,
            "huddle_type": huddle_type,
            "key_topics": key_topics[:5],
            "action_items": action_items[:5],
            "decisions_made": [],
            "questions_raised": [],
            "sentiment": "neutral",
            "engagement": "medium"
        }
