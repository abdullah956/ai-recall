"""
Hierarchical Meeting Summarization System
Individual → 7-day → 14-day → 28-day → etc.
"""
import os
import json
import time
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
from django.utils import timezone
from django.db.models import Q
from openai import OpenAI
from django.conf import settings
from .models import MeetingSummary
from .hierarchical_models import WeeklySummary, BiWeeklySummary, MonthlySummary, BiMonthlySummary, QuarterlySummary

logger = logging.getLogger(__name__)

class HierarchicalSummarizationService:
    """Service for hierarchical meeting summarization"""
    
    def __init__(self):
        self.client = OpenAI(api_key=settings.OPENAI_API_KEY)
        self.model = "gpt-4o-mini"
    
    def generate_weekly_summary(self, user, start_date: datetime, end_date: datetime) -> WeeklySummary:
        """Generate 7-day summary from individual meeting summaries"""
        
        # Get all meeting summaries from the 7-day period for this user
        meeting_summaries = MeetingSummary.objects.filter(
            bot__user=user,
            created_at__date__range=[start_date, end_date],
            is_processed=True
        ).order_by('created_at')
        
        if not meeting_summaries.exists():
            logger.warning(f"No meeting summaries found for period {start_date} to {end_date}")
            return None
        
        # Prepare summaries data for synthesis
        summaries_data = []
        for summary in meeting_summaries:
            summaries_data.append({
                "meeting_title": summary.meeting_title,
                "executive_summary": summary.summary_text,
                "key_topics": summary.key_topics,
                "decisions_made": summary.decisions_made,
                "action_items": summary.action_items,
                "participants": summary.participants,
                "meeting_type": summary.meeting_type,
                "sentiment": summary.sentiment,
                "created_at": summary.created_at.isoformat()
            })
        
        # Generate weekly synthesis
        weekly_prompt = f"""
<role and task>
Read the following collection of meeting summaries from the past 7 days and provide a comprehensive weekly synthesis. The purpose of this summary is to create a strategic-level overview that captures the most important developments, decisions, and patterns from the week.

Here is how to prepare an excellent 7-day synthesis:

**Metadata and Period Context (Place at Top):**

- Period covered: {start_date.strftime('%Y-%m-%d')} - {end_date.strftime('%Y-%m-%d')}
- Week theme: [2-3 words capturing the dominant focus]
- Key metadata tags: [comprehensive keyword string including all project names, key initiatives, people mentioned, metrics discussed, strategic themes, and time-sensitive items]

**Executive Summary (Place Immediately After Metadata):**
Provide a concise 3-5 bullet point summary of the most critical items from this period:

- The single most important strategic development or decision
- Key performance metrics or results that impact the business
- Major shifts in strategy or approach
- Critical deadlines or time-sensitive items
- Emerging risks or opportunities requiring immediate attention

**Priority Information to Extract:**

- Identify the 3-5 most critical business developments or decisions from the week, regardless of which meeting they came from
- Surface recurring themes or topics that appeared across multiple meetings
- Highlight any strategic shifts, pivots, or new directions in marketing strategy or business operations
- Extract all key performance metrics, data points, and quantitative insights mentioned across all meetings, consolidating them into a unified view
- Note any contradictions, conflicts, or evolving perspectives on the same topics across different meetings

**Key Decisions Log (Ultra-Clear Format):**
For each major decision, provide:

- DECISION: [Exact decision made]
- DECISION MAKER: [Name and title of person who made the final call]
- DATE/MEETING: [When and where decision was made]
- NEXT STEPS: [Specific actions to be taken]
- RESPONSIBLE PARTIES: [Who owns each next step]
- TIMELINE: [Deadlines or expected completion dates]
- DEPENDENCIES: [What this decision impacts or requires]

**Action and Accountability Tracking:**

- List all action items and commitments, especially those with deadlines or dependencies
- Identify any decisions that were revisited or modified throughout the week
- Note any items at risk or behind schedule

**People and Leadership Patterns:**

- Track who drove key initiatives or proposals across the week
- Note emerging leadership on specific topics or projects
- Identify cross-functional collaboration patterns

**Strategic Intelligence:**

- Pull out competitive intelligence, market insights, or customer feedback that has strategic implications
- Highlight any early warning signals, risks, or opportunities that emerged
- Note any learnings or insights that could impact future planning

**Quotable Moments:**

- Select only the most impactful direct quotes from the week that capture critical strategic thinking, major decisions, or unique insights
- Limit to 3-5 quotes maximum, ensuring each one adds unique value
- Include speaker name and context for each quote

**Synthesis Guidelines:**

- Maintain the original language and terminology used in the meetings
- When the same topic was discussed multiple times, create a consolidated view showing the progression of thinking
- Prioritize information by business impact, not by meeting frequency or recency
- Do not add interpretive commentary beyond what was explicitly discussed

</role and task>

Meeting Summaries Data:
{json.dumps(summaries_data, indent=2)}

Return a comprehensive JSON response with this structure:
{{
  "period_covered": "{start_date.strftime('%Y-%m-%d')} - {end_date.strftime('%Y-%m-%d')}",
  "week_theme": "2-3 words capturing dominant focus",
  "metadata_tags": ["tag1", "tag2", "tag3"],
  "executive_summary": ["bullet1", "bullet2", "bullet3", "bullet4", "bullet5"],
  "critical_developments": ["development1", "development2", "development3"],
  "recurring_themes": ["theme1", "theme2", "theme3"],
  "strategic_shifts": ["shift1", "shift2"],
  "key_metrics": [{{"metric": "value", "context": "explanation"}}],
  "key_decisions": [
    {{
      "decision": "exact decision",
      "decision_maker": "name and title",
      "date_meeting": "when and where",
      "next_steps": ["step1", "step2"],
      "responsible_parties": ["person1", "person2"],
      "timeline": "deadlines",
      "dependencies": ["dep1", "dep2"]
    }}
  ],
  "action_items": [
    {{
      "action": "description",
      "assignee": "person",
      "deadline": "date",
      "priority": "high/medium/low",
      "status": "status"
    }}
  ],
  "leadership_patterns": [
    {{
      "person": "name",
      "initiatives": ["initiative1", "initiative2"],
      "leadership_areas": ["area1", "area2"]
    }}
  ],
  "strategic_intelligence": [
    {{
      "type": "competitive/market/customer",
      "insight": "description",
      "implications": "strategic impact"
    }}
  ],
  "quotable_moments": [
    {{
      "quote": "exact quote",
      "speaker": "speaker name",
      "context": "when/why said",
      "impact": "why this quote matters"
    }}
  ],
  "risks_opportunities": [
    {{
      "type": "risk/opportunity",
      "description": "what it is",
      "urgency": "high/medium/low",
      "next_steps": ["action1", "action2"]
    }}
  ]
}}
"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a strategic meeting synthesis assistant. Always respond with valid JSON only."},
                    {"role": "user", "content": weekly_prompt}
                ],
                max_tokens=4000,
                temperature=0.3,
                response_format={"type": "json_object"}
            )
            
            weekly_data = json.loads(response.choices[0].message.content.strip())
            
            # Create or update WeeklySummary
            weekly_summary, created = WeeklySummary.objects.update_or_create(
                user=user,
                start_date=start_date,
                end_date=end_date,
                defaults={
                    'summary_data': weekly_data,
                    'meeting_count': meeting_summaries.count(),
                    'is_processed': True,
                    'processing_time_seconds': time.time()
                }
            )
            
            logger.info(f"✅ Generated weekly summary for {start_date} to {end_date}")
            return weekly_summary
            
        except Exception as e:
            logger.error(f"❌ Error generating weekly summary: {e}")
            return None
    
    def generate_biweekly_summary(self, user, week1_summary: WeeklySummary, week2_summary: WeeklySummary) -> BiWeeklySummary:
        """Generate 14-day summary from two 7-day summaries"""
        
        biweekly_prompt = f"""
<role and task>
Read the following two 7-day period summaries and provide a comprehensive bi-weekly synthesis. The purpose of this summary is to create a higher-level strategic overview that identifies patterns, progress, and key developments across the two-week period by analyzing the weekly summaries.

Here is how to prepare an excellent 14-day synthesis:

**Metadata and Period Context (Place at Top):**

- Period covered: {week1_summary.start_date} - {week2_summary.end_date}
- Period theme: [3-5 words capturing the dominant strategic focus across both weeks]
- Week 1 vs Week 2 momentum: [Brief comparison of focus/energy between weeks based on the summaries]
- Consolidated metadata tags: [merge and deduplicate keywords from both weekly summaries, adding any new cross-week patterns]

**Executive Summary (Place Immediately After Metadata):**
Provide a concise 5-7 bullet point summary synthesizing both weekly summaries:

- The most significant strategic accomplishment or decision across both weeks
- Key performance trends visible when comparing Week 1 to Week 2 metrics
- Major strategic pivots or course corrections between weeks
- Progress on priorities identified in Week 1's summary
- New initiatives or priorities that emerged in Week 2
- Critical risks or challenges that persisted or escalated across both weeks
- Items from Week 2 requiring immediate attention going forward

**Cross-Week Pattern Analysis:**

- Compare the executive summaries from both weeks to identify shifts in focus
- Identify decisions or topics that appear in both weekly summaries (showing persistence)
- Note topics that disappeared from Week 1 to Week 2 (deprioritized or resolved)
- Surface new themes that emerged in Week 2 not present in Week 1
- Analyze changes in urgency or priority between the two summaries

**Consolidated Key Decisions Log:**
Merge decisions from both weekly summaries, noting:

- DECISION: [Exact decision from weekly summary]
- WEEK: [Week 1 or Week 2]
- DECISION MAKER: [From weekly summary]
- EVOLUTION: [If the same topic appears in both weeks, note how the decision evolved]
- CURRENT STATUS: [Latest status from Week 2 if available]
- NEXT STEPS: [Most recent next steps from either summary]
- RESPONSIBLE PARTIES: [Current ownership]
- TIMELINE: [Updated timeline if changed between weeks]

**Progress and Velocity Assessment:**

- Compare Week 1's "next steps" with Week 2's accomplishments
- Identify which Week 1 decisions led to Week 2 actions
- Note completion rate of Week 1 commitments
- Track acceleration or deceleration of initiatives mentioned in both summaries
- Highlight any stalled items that appear unresolved in both weeks

**Strategic Evolution Analysis:**

- Document how strategies or approaches shifted between the two weekly summaries
- Compare Week 1's identified risks with Week 2's outcomes
- Note which Week 1 opportunities were pursued in Week 2
- Identify learnings from Week 1 that influenced Week 2 decisions
- Surface strategic themes that strengthened or weakened across the period

**Metrics and Performance Synthesis:**

- Create a consolidated view of all metrics from both weekly summaries
- Show week-over-week changes for any metrics appearing in both summaries
- Highlight significant improvements or deteriorations
- Note any new KPIs introduced in Week 2
- Identify metric trends that suggest broader patterns

**People and Leadership Continuity:**

- Track which leaders/decision makers appear in both weekly summaries
- Note changes in ownership or responsibility between weeks
- Identify consistent vs. changing team involvement
- Highlight any leadership transitions or emerging authorities

**Risk and Opportunity Evolution:**

- Compare Week 1's identified risks with Week 2's risk status
- Track which opportunities from Week 1 were acted upon in Week 2
- Note new risks or opportunities that emerged in Week 2
- Identify any risks that materialized between weeks
- Surface persistent challenges appearing in both summaries

**Most Impactful Quotes Across Both Weeks:**

- Select 5-7 quotes from across both summaries that best capture:
    - The overall period's strategic direction
    - Major realizations or pivots
    - Critical commitments made
    - Key insights that shaped decisions
- Prioritize quotes that explain the "why" behind major changes

**Momentum Going Forward:**

- Based on Week 2's summary, list critical open items
- Identify accelerating initiatives likely to dominate the next period
- Note any scheduled decisions or deadlines approaching
- Highlight dependencies or blockers that persist
- Surface early signals of future strategic shifts

**Synthesis Guidelines:**

- Focus on connections and progressions between the two weekly summaries
- Avoid repeating information unless showing evolution or persistence
- Prioritize insights that emerge from comparing both weeks over isolated events
- Maintain the language and terminology from the original summaries
- Highlight what changed, what stayed the same, and what emerged
- Do not add interpretive commentary beyond synthesizing what was in the weekly summaries

</role and task>

Week 1 Summary:
{json.dumps(week1_summary.summary_data, indent=2)}

Week 2 Summary:
{json.dumps(week2_summary.summary_data, indent=2)}

Return a comprehensive JSON response with this structure:
{{
  "period_covered": "{week1_summary.start_date} - {week2_summary.end_date}",
  "period_theme": "3-5 words capturing dominant strategic focus",
  "week1_vs_week2_momentum": "brief comparison of focus/energy",
  "consolidated_metadata_tags": ["tag1", "tag2", "tag3"],
  "executive_summary": ["bullet1", "bullet2", "bullet3", "bullet4", "bullet5", "bullet6", "bullet7"],
  "cross_week_patterns": [
    {{
      "pattern": "description",
      "week1_evidence": "what happened in week 1",
      "week2_evidence": "what happened in week 2",
      "evolution": "how it changed"
    }}
  ],
  "consolidated_decisions": [
    {{
      "decision": "exact decision",
      "week": "Week 1 or Week 2",
      "decision_maker": "name",
      "evolution": "how decision evolved",
      "current_status": "latest status",
      "next_steps": ["step1", "step2"],
      "responsible_parties": ["person1", "person2"],
      "timeline": "updated timeline"
    }}
  ],
  "progress_velocity": [
    {{
      "initiative": "name",
      "week1_status": "where it was",
      "week2_status": "where it is now",
      "progress_rate": "fast/medium/slow",
      "completion_percentage": "X%"
    }}
  ],
  "strategic_evolution": [
    {{
      "area": "strategy area",
      "week1_approach": "how it was approached in week 1",
      "week2_approach": "how it was approached in week 2",
      "key_changes": ["change1", "change2"],
      "drivers": ["what drove the change"]
    }}
  ],
  "metrics_synthesis": [
    {{
      "metric": "metric name",
      "week1_value": "value in week 1",
      "week2_value": "value in week 2",
      "change": "improvement/decline/stable",
      "trend": "upward/downward/flat"
    }}
  ],
  "leadership_continuity": [
    {{
      "person": "name",
      "week1_contributions": ["contribution1", "contribution2"],
      "week2_contributions": ["contribution1", "contribution2"],
      "leadership_evolution": "how their role evolved"
    }}
  ],
  "risk_opportunity_evolution": [
    {{
      "item": "risk or opportunity name",
      "week1_status": "status in week 1",
      "week2_status": "status in week 2",
      "evolution": "how it changed",
      "current_priority": "high/medium/low"
    }}
  ],
  "impactful_quotes": [
    {{
      "quote": "exact quote",
      "speaker": "speaker name",
      "week": "Week 1 or Week 2",
      "context": "when/why said",
      "strategic_impact": "why this quote matters"
    }}
  ],
  "momentum_forward": [
    {{
      "item": "critical item",
      "urgency": "high/medium/low",
      "deadline": "when due",
      "dependencies": ["dep1", "dep2"],
      "next_actions": ["action1", "action2"]
    }}
  ]
}}
"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a strategic bi-weekly synthesis assistant. Always respond with valid JSON only."},
                    {"role": "user", "content": biweekly_prompt}
                ],
                max_tokens=5000,
                temperature=0.3,
                response_format={"type": "json_object"}
            )
            
            biweekly_data = json.loads(response.choices[0].message.content.strip())
            
            # Create BiWeeklySummary
            biweekly_summary, created = BiWeeklySummary.objects.update_or_create(
                user=user,
                start_date=week1_summary.start_date,
                end_date=week2_summary.end_date,
                defaults={
                    'summary_data': biweekly_data,
                    'week1_summary': week1_summary,
                    'week2_summary': week2_summary,
                    'is_processed': True,
                    'processing_time_seconds': time.time()
                }
            )
            
            logger.info(f"✅ Generated bi-weekly summary for {week1_summary.start_date} to {week2_summary.end_date}")
            return biweekly_summary
            
        except Exception as e:
            logger.error(f"❌ Error generating bi-weekly summary: {e}")
            return None
    
    def generate_monthly_summary(self, user, biweekly1: BiWeeklySummary, biweekly2: BiWeeklySummary) -> MonthlySummary:
        """Generate 28-day summary from two 14-day summaries"""
        
        monthly_prompt = f"""
<role and task>
Read the following two 14-day period summaries and provide a comprehensive monthly synthesis. The purpose of this summary is to create a high-level strategic overview that identifies major patterns, achievements, and strategic developments across the month by analyzing the bi-weekly summaries.

**Metadata and Period Context (Place at Top):**

- Period covered: {biweekly1.start_date} - {biweekly2.end_date}
- Month theme: [4-6 words capturing the dominant strategic focus across the month]
- First Half vs Second Half momentum: [Brief comparison of focus/energy between the two bi-weekly periods]
- Consolidated metadata tags: [merge and deduplicate keywords from both bi-weekly summaries, adding any new month-long patterns]

**Executive Summary (Place Immediately After Metadata):**
Provide a concise 7-10 bullet point summary synthesizing both bi-weekly summaries:

- The most significant strategic accomplishment or decision across the month
- Key performance trends visible when comparing first half to second half metrics
- Major strategic pivots or course corrections between bi-weekly periods
- Progress on priorities identified in the first bi-weekly summary
- New initiatives or priorities that emerged in the second bi-weekly period
- Critical risks or challenges that persisted or escalated across the month
- Items from the second bi-weekly period requiring immediate attention going forward
- Overall month performance and key achievements
- Strategic lessons learned across the month
- Forward-looking priorities for the next month

**Month-Long Pattern Analysis:**

- Compare the executive summaries from both bi-weekly periods to identify shifts in focus
- Identify decisions or topics that appear in both bi-weekly summaries (showing persistence)
- Note topics that disappeared from first half to second half (deprioritized or resolved)
- Surface new themes that emerged in the second half not present in the first half
- Analyze changes in urgency or priority between the two bi-weekly periods
- Identify month-long trends and patterns

**Consolidated Strategic Decisions:**

- Merge all major decisions from both bi-weekly periods
- Show evolution of decisions across the month
- Identify decision patterns and leadership styles
- Note any major strategic pivots or course corrections
- Highlight decisions that had month-long impact

**Performance and Metrics Synthesis:**

- Create a consolidated view of all metrics from both bi-weekly periods
- Show month-over-month changes and trends
- Highlight significant improvements or deteriorations
- Identify metric patterns that suggest broader strategic insights
- Note any new KPIs introduced during the month

**Leadership and Team Evolution:**

- Track leadership patterns across the month
- Note changes in ownership or responsibility
- Identify emerging leaders or authority shifts
- Highlight cross-functional collaboration patterns
- Track team dynamics and engagement

**Risk and Opportunity Management:**

- Compare first half risks with second half outcomes
- Track which opportunities were pursued
- Note new risks or opportunities that emerged
- Identify any risks that materialized
- Surface persistent challenges

**Strategic Insights and Learnings:**

- Extract key strategic insights from the month
- Identify patterns in decision-making
- Note successful strategies and approaches
- Highlight areas for improvement
- Capture institutional knowledge gained

**Most Impactful Quotes Across the Month:**

- Select 7-10 quotes that best capture the month's strategic direction
- Include quotes from both bi-weekly periods
- Prioritize quotes that explain major changes or decisions
- Focus on quotes that reveal strategic thinking

**Momentum and Priorities for Next Month:**

- List critical open items requiring attention
- Identify accelerating initiatives
- Note upcoming deadlines and decisions
- Highlight dependencies and blockers
- Surface early signals of future strategic shifts

</role and task>

First Bi-Weekly Summary:
{json.dumps(biweekly1.summary_data, indent=2)}

Second Bi-Weekly Summary:
{json.dumps(biweekly2.summary_data, indent=2)}

Return a comprehensive JSON response with this structure:
{{
  "period_covered": "{biweekly1.start_date} - {biweekly2.end_date}",
  "month_theme": "4-6 words capturing dominant strategic focus",
  "first_half_vs_second_half_momentum": "brief comparison of focus/energy",
  "consolidated_metadata_tags": ["tag1", "tag2", "tag3"],
  "executive_summary": ["bullet1", "bullet2", "bullet3", "bullet4", "bullet5", "bullet6", "bullet7", "bullet8", "bullet9", "bullet10"],
  "month_long_patterns": [
    {{
      "pattern": "description",
      "first_half_evidence": "what happened in first half",
      "second_half_evidence": "what happened in second half",
      "evolution": "how it changed",
      "strategic_impact": "why this pattern matters"
    }}
  ],
  "consolidated_strategic_decisions": [
    {{
      "decision": "exact decision",
      "period": "First Half or Second Half",
      "decision_maker": "name",
      "evolution": "how decision evolved",
      "month_impact": "impact across the month",
      "current_status": "latest status",
      "strategic_importance": "high/medium/low"
    }}
  ],
  "performance_metrics_synthesis": [
    {{
      "metric": "metric name",
      "first_half_value": "value in first half",
      "second_half_value": "value in second half",
      "month_trend": "upward/downward/flat",
      "strategic_implication": "what this means strategically"
    }}
  ],
  "leadership_evolution": [
    {{
      "person": "name",
      "first_half_role": "role in first half",
      "second_half_role": "role in second half",
      "leadership_areas": ["area1", "area2"],
      "impact": "strategic impact"
    }}
  ],
  "risk_opportunity_management": [
    {{
      "item": "risk or opportunity name",
      "first_half_status": "status in first half",
      "second_half_status": "status in second half",
      "resolution": "how it was resolved or evolved",
      "lessons_learned": "key learnings"
    }}
  ],
  "strategic_insights": [
    {{
      "insight": "strategic insight",
      "evidence": "what supports this insight",
      "implications": "what this means for strategy",
      "action_required": "what needs to be done"
    }}
  ],
  "impactful_quotes": [
    {{
      "quote": "exact quote",
      "speaker": "speaker name",
      "period": "First Half or Second Half",
      "context": "when/why said",
      "strategic_impact": "why this quote matters"
    }}
  ],
  "momentum_forward": [
    {{
      "priority": "priority item",
      "urgency": "high/medium/low",
      "deadline": "when due",
      "dependencies": ["dep1", "dep2"],
      "success_metrics": ["metric1", "metric2"]
    }}
  ]
}}
"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a strategic monthly synthesis assistant. Always respond with valid JSON only."},
                    {"role": "user", "content": monthly_prompt}
                ],
                max_tokens=6000,
                temperature=0.3,
                response_format={"type": "json_object"}
            )
            
            monthly_data = json.loads(response.choices[0].message.content.strip())
            
            # Create MonthlySummary
            monthly_summary, created = MonthlySummary.objects.update_or_create(
                user=user,
                start_date=biweekly1.start_date,
                end_date=biweekly2.end_date,
                defaults={
                    'summary_data': monthly_data,
                    'first_biweekly': biweekly1,
                    'second_biweekly': biweekly2,
                    'is_processed': True,
                    'processing_time_seconds': time.time()
                }
            )
            
            logger.info(f"✅ Generated monthly summary for {biweekly1.start_date} to {biweekly2.end_date}")
            return monthly_summary
            
        except Exception as e:
            logger.error(f"❌ Error generating monthly summary: {e}")
            return None
    
    def generate_bimonthly_summary(self, user, monthly1: MonthlySummary, monthly2: MonthlySummary) -> BiMonthlySummary:
        """Generate 60-day bi-monthly summary from two 30-day monthly summaries"""
        
        bimonthly_prompt = f"""
<role and task>
Read the following two 30-day monthly summaries and provide a comprehensive bi-monthly synthesis. The purpose of this summary is to create a strategic business overview that identifies major patterns, achievements, and strategic developments across the 60-day period by analyzing the monthly summaries.

**Metadata and Period Context (Place at Top):**

- Period covered: {monthly1.start_date} - {monthly2.end_date}
- Bi-monthly theme: [5-7 words capturing the dominant strategic focus across both months]
- Month 1 vs Month 2 momentum: [Brief comparison of focus/energy between the two monthly periods]
- Consolidated metadata tags: [merge and deduplicate keywords from both monthly summaries, adding any new bi-monthly patterns]

**Executive Summary (Place Immediately After Metadata):**
Provide a concise 8-12 bullet point summary synthesizing both monthly summaries:

- The most significant strategic accomplishment or decision across the bi-monthly period
- Key performance trends visible when comparing Month 1 to Month 2 metrics
- Major strategic pivots or course corrections between monthly periods
- Progress on priorities identified in Month 1's summary
- New initiatives or priorities that emerged in Month 2
- Critical risks or challenges that persisted or escalated across both months
- Items from Month 2 requiring immediate attention going forward
- Overall bi-monthly performance and key achievements
- Strategic lessons learned across the 60-day period
- Forward-looking priorities for the next bi-monthly period
- Cross-month collaboration and leadership patterns
- Resource allocation and efficiency improvements

**Bi-Monthly Pattern Analysis:**

- Compare the executive summaries from both monthly periods to identify shifts in focus
- Identify decisions or topics that appear in both monthly summaries (showing persistence)
- Note topics that disappeared from Month 1 to Month 2 (deprioritized or resolved)
- Surface new themes that emerged in Month 2 not present in Month 1
- Analyze changes in urgency or priority between the two monthly periods
- Identify bi-monthly trends and patterns

**Consolidated Strategic Decisions:**

- Merge all major decisions from both monthly periods
- Show evolution of decisions across the bi-monthly period
- Identify decision patterns and leadership styles
- Note any major strategic pivots or course corrections
- Highlight decisions that had bi-monthly impact

**Performance and Metrics Synthesis:**

- Create a consolidated view of all metrics from both monthly summaries
- Show month-over-month changes for any metrics appearing in both summaries
- Highlight significant improvements or deteriorations
- Note any new KPIs introduced in Month 2
- Identify metric trends that suggest broader patterns

**People and Leadership Continuity:**

- Track which leaders/decision makers appear in both monthly summaries
- Note changes in ownership or responsibility between months
- Identify consistent vs. changing team involvement
- Highlight any leadership transitions or emerging authorities

**Risk and Opportunity Evolution:**

- Compare Month 1's identified risks with Month 2's risk status
- Track which opportunities from Month 1 were acted upon in Month 2
- Note new risks or opportunities that emerged in Month 2
- Identify any risks that materialized between months
- Surface persistent challenges appearing in both summaries

**Most Impactful Quotes Across Both Months:**

- Select 6-8 quotes from across both summaries that best capture:
    - The overall bi-monthly period's strategic direction
    - Major realizations or pivots
    - Critical commitments made
    - Key insights that shaped decisions
- Prioritize quotes that explain the "why" behind major changes

**Momentum Going Forward:**

- Based on Month 2's summary, list critical open items
- Identify accelerating initiatives likely to dominate the next period
- Note any scheduled decisions or deadlines approaching
- Highlight dependencies or blockers that persist
- Surface early signals of future strategic shifts

**Synthesis Guidelines:**

- Focus on connections and progressions between the two monthly summaries
- Avoid repeating information unless showing evolution or persistence
- Prioritize insights that emerge from comparing both months over isolated events
- Maintain the language and terminology from the original summaries
- Highlight what changed, what stayed the same, and what emerged
- Do not add interpretive commentary beyond synthesizing what was in the monthly summaries

</role and task>

Bi-Monthly Summaries Data:
{json.dumps([
    {
        "month": 1,
        "start_date": monthly1.start_date.isoformat(),
        "end_date": monthly1.end_date.isoformat(),
        "summary_data": monthly1.summary_data,
        "created_at": monthly1.created_at.isoformat()
    },
    {
        "month": 2,
        "start_date": monthly2.start_date.isoformat(),
        "end_date": monthly2.end_date.isoformat(),
        "summary_data": monthly2.summary_data,
        "created_at": monthly2.created_at.isoformat()
    }
], indent=2)}

Return a comprehensive JSON response with this structure:
{{
  "period_metadata": {{
    "period_covered": "{monthly1.start_date} - {monthly2.end_date}",
    "bi_monthly_theme": "theme description",
    "month1_vs_month2_momentum": "comparison",
    "consolidated_metadata_tags": ["tag1", "tag2", "tag3"]
  }},
  "executive_summary": [
    "bullet point 1",
    "bullet point 2",
    "bullet point 3"
  ],
  "bi_monthly_patterns": [
    {{
      "pattern_type": "trend/theme/decision",
      "description": "what it is",
      "persistence": "appears in both months",
      "evolution": "how it changed"
    }}
  ],
  "consolidated_decisions": [
    {{
      "decision": "what was decided",
      "month": "Month 1 or Month 2",
      "decision_maker": "who decided",
      "evolution": "how decision evolved",
      "current_status": "latest status",
      "impact": "bi-monthly impact"
    }}
  ],
  "performance_metrics": [
    {{
      "metric": "metric name",
      "month1_value": "value",
      "month2_value": "value",
      "trend": "improving/declining/stable",
      "significance": "why it matters"
    }}
  ],
  "leadership_patterns": [
    {{
      "person": "name",
      "consistency": "appears in both months",
      "leadership_areas": ["area1", "area2"],
      "evolution": "how leadership changed"
    }}
  ],
  "risks_opportunities": [
    {{
      "type": "risk/opportunity",
      "description": "what it is",
      "month1_status": "status in month 1",
      "month2_status": "status in month 2",
      "evolution": "how it changed",
      "urgency": "high/medium/low"
    }}
  ],
  "impactful_quotes": [
    {{
      "quote": "exact quote",
      "speaker": "speaker name",
      "month": "Month 1 or Month 2",
      "context": "when/why said",
      "impact": "why this quote matters"
    }}
  ],
  "momentum_forward": [
    "critical item 1",
    "critical item 2",
    "critical item 3"
  ]
}}
"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a strategic business synthesis assistant. Always respond with valid JSON only."},
                    {"role": "user", "content": bimonthly_prompt}
                ],
                max_tokens=3000,
                temperature=0.3,
                response_format={"type": "json_object"}
            )
            
            summary_text = response.choices[0].message.content.strip()
            summary_data = json.loads(summary_text)
            
            # Create BiMonthlySummary
            bimonthly_summary = BiMonthlySummary.objects.create(
                user=user,
                start_date=monthly1.start_date,
                end_date=monthly2.end_date,
                summary_data=summary_data,
                first_monthly=monthly1,
                second_monthly=monthly2,
                is_processed=True,
                processing_time_seconds=time.time()
            )
            
            logger.info(f"✅ Generated bi-monthly summary for {monthly1.start_date} to {monthly2.end_date}")
            return bimonthly_summary
            
        except Exception as e:
            logger.error(f"❌ Error generating bi-monthly summary: {e}")
            return None
    
    def generate_quarterly_summary(self, user, monthly1: MonthlySummary, monthly2: MonthlySummary, monthly3: MonthlySummary) -> QuarterlySummary:
        """Generate 90-day quarterly summary from three 30-day monthly summaries"""
        
        quarterly_prompt = f"""
<role and task>
Read the following three 30-day monthly summaries and provide a comprehensive quarterly synthesis. The purpose of this summary is to create a high-level strategic business overview that identifies major patterns, achievements, and strategic developments across the 90-day period by analyzing the monthly summaries.

**Metadata and Period Context (Place at Top):**

- Period covered: {monthly1.start_date} - {monthly3.end_date}
- Quarterly theme: [6-8 words capturing the dominant strategic focus across the quarter]
- Month 1 vs Month 2 vs Month 3 momentum: [Brief comparison of focus/energy between the three monthly periods]
- Consolidated metadata tags: [merge and deduplicate keywords from all three monthly summaries, adding any new quarterly patterns]

**Executive Summary (Place Immediately After Metadata):**
Provide a concise 10-15 bullet point summary synthesizing both bi-monthly summaries:

- The most significant strategic accomplishment or decision across the quarter
- Key performance trends visible when comparing first half to second half metrics
- Major strategic pivots or course corrections between bi-monthly periods
- Progress on priorities identified in the first bi-monthly summary
- New initiatives or priorities that emerged in the second bi-monthly period
- Critical risks or challenges that persisted or escalated across the quarter
- Items from the second bi-monthly period requiring immediate attention going forward
- Overall quarterly performance and key achievements
- Strategic lessons learned across the 90-day period
- Forward-looking priorities for the next quarter
- Cross-quarter collaboration and leadership patterns
- Resource allocation and efficiency improvements
- Market positioning and competitive advantages gained
- Organizational development and team growth
- Innovation and process improvements

**Quarterly Pattern Analysis:**

- Compare the executive summaries from both bi-monthly periods to identify shifts in focus
- Identify decisions or topics that appear in both bi-monthly summaries (showing persistence)
- Note topics that disappeared from first half to second half (deprioritized or resolved)
- Surface new themes that emerged in the second half not present in the first half
- Analyze changes in urgency or priority between the two bi-monthly periods
- Identify quarterly trends and patterns

**Consolidated Strategic Decisions:**

- Merge all major decisions from both bi-monthly periods
- Show evolution of decisions across the quarter
- Identify decision patterns and leadership styles
- Note any major strategic pivots or course corrections
- Highlight decisions that had quarterly impact

**Performance and Metrics Synthesis:**

- Create a consolidated view of all metrics from both bi-monthly summaries
- Show half-over-half changes for any metrics appearing in both summaries
- Highlight significant improvements or deteriorations
- Note any new KPIs introduced in the second bi-monthly period
- Identify metric trends that suggest broader patterns

**People and Leadership Continuity:**

- Track which leaders/decision makers appear in both bi-monthly summaries
- Note changes in ownership or responsibility between periods
- Identify consistent vs. changing team involvement
- Highlight any leadership transitions or emerging authorities

**Risk and Opportunity Evolution:**

- Compare first half's identified risks with second half's risk status
- Track which opportunities from first half were acted upon in second half
- Note new risks or opportunities that emerged in second half
- Identify any risks that materialized between periods
- Surface persistent challenges appearing in both summaries

**Most Impactful Quotes Across the Quarter:**

- Select 8-10 quotes from across both summaries that best capture:
    - The overall quarterly period's strategic direction
    - Major realizations or pivots
    - Critical commitments made
    - Key insights that shaped decisions
- Prioritize quotes that explain the "why" behind major changes

**Momentum Going Forward:**

- Based on second half's summary, list critical open items
- Identify accelerating initiatives likely to dominate the next quarter
- Note any scheduled decisions or deadlines approaching
- Highlight dependencies or blockers that persist
- Surface early signals of future strategic shifts

**Synthesis Guidelines:**

- Focus on connections and progressions between the two bi-monthly summaries
- Avoid repeating information unless showing evolution or persistence
- Prioritize insights that emerge from comparing both periods over isolated events
- Maintain the language and terminology from the original summaries
- Highlight what changed, what stayed the same, and what emerged
- Do not add interpretive commentary beyond synthesizing what was in the bi-monthly summaries

</role and task>

Quarterly Summaries Data:
{json.dumps([
    {
        "month": 1,
        "start_date": monthly1.start_date.isoformat(),
        "end_date": monthly1.end_date.isoformat(),
        "summary_data": monthly1.summary_data,
        "created_at": monthly1.created_at.isoformat()
    },
    {
        "month": 2,
        "start_date": monthly2.start_date.isoformat(),
        "end_date": monthly2.end_date.isoformat(),
        "summary_data": monthly2.summary_data,
        "created_at": monthly2.created_at.isoformat()
    },
    {
        "month": 3,
        "start_date": monthly3.start_date.isoformat(),
        "end_date": monthly3.end_date.isoformat(),
        "summary_data": monthly3.summary_data,
        "created_at": monthly3.created_at.isoformat()
    }
], indent=2)}

Return a comprehensive JSON response with this structure:
{{
  "period_metadata": {{
    "period_covered": "{monthly1.start_date} - {monthly3.end_date}",
    "quarterly_theme": "theme description",
    "first_half_vs_second_half_momentum": "comparison",
    "consolidated_metadata_tags": ["tag1", "tag2", "tag3"]
  }},
  "executive_summary": [
    "bullet point 1",
    "bullet point 2",
    "bullet point 3"
  ],
  "quarterly_patterns": [
    {{
      "pattern_type": "trend/theme/decision",
      "description": "what it is",
      "persistence": "appears in both periods",
      "evolution": "how it changed"
    }}
  ],
  "consolidated_decisions": [
    {{
      "decision": "what was decided",
      "period": "First Half or Second Half",
      "decision_maker": "who decided",
      "evolution": "how decision evolved",
      "current_status": "latest status",
      "impact": "quarterly impact"
    }}
  ],
  "performance_metrics": [
    {{
      "metric": "metric name",
      "first_half_value": "value",
      "second_half_value": "value",
      "trend": "improving/declining/stable",
      "significance": "why it matters"
    }}
  ],
  "leadership_patterns": [
    {{
      "person": "name",
      "consistency": "appears in both periods",
      "leadership_areas": ["area1", "area2"],
      "evolution": "how leadership changed"
    }}
  ],
  "risks_opportunities": [
    {{
      "type": "risk/opportunity",
      "description": "what it is",
      "first_half_status": "status in first half",
      "second_half_status": "status in second half",
      "evolution": "how it changed",
      "urgency": "high/medium/low"
    }}
  ],
  "impactful_quotes": [
    {{
      "quote": "exact quote",
      "speaker": "speaker name",
      "period": "First Half or Second Half",
      "context": "when/why said",
      "impact": "why this quote matters"
    }}
  ],
  "momentum_forward": [
    "critical item 1",
    "critical item 2",
    "critical item 3"
  ]
}}
"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a strategic business synthesis assistant. Always respond with valid JSON only."},
                    {"role": "user", "content": quarterly_prompt}
                ],
                max_tokens=3000,
                temperature=0.3,
                response_format={"type": "json_object"}
            )
            
            summary_text = response.choices[0].message.content.strip()
            summary_data = json.loads(summary_text)
            
            # Create QuarterlySummary
            quarterly_summary = QuarterlySummary.objects.create(
                user=user,
                start_date=monthly1.start_date,
                end_date=monthly3.end_date,
                summary_data=summary_data,
                first_monthly=monthly1,
                second_monthly=monthly2,
                third_monthly=monthly3,
                is_processed=True,
                processing_time_seconds=time.time()
            )
            
            logger.info(f"✅ Generated quarterly summary for {monthly1.start_date} to {monthly3.end_date}")
            return quarterly_summary
            
        except Exception as e:
            logger.error(f"❌ Error generating quarterly summary: {e}")
            return None
    
    def auto_generate_hierarchical_summaries(self, user):
        """Automatically generate all hierarchical summaries"""
        
        # Generate weekly summaries for the past 4 weeks
        end_date = timezone.now().date()
        start_date = end_date - timedelta(days=28)
        
        weekly_summaries = []
        current_date = start_date
        
        while current_date < end_date:
            week_end = min(current_date + timedelta(days=6), end_date)
            weekly_summary = self.generate_weekly_summary(user, current_date, week_end)
            if weekly_summary:
                weekly_summaries.append(weekly_summary)
            current_date = week_end + timedelta(days=1)
        
        # Generate bi-weekly summaries
        biweekly_summaries = []
        for i in range(0, len(weekly_summaries), 2):
            if i + 1 < len(weekly_summaries):
                biweekly = self.generate_biweekly_summary(
                    user,
                    weekly_summaries[i], 
                    weekly_summaries[i + 1]
                )
                if biweekly:
                    biweekly_summaries.append(biweekly)
        
        # Generate monthly summary
        if len(biweekly_summaries) >= 2:
            monthly = self.generate_monthly_summary(
                user,
                biweekly_summaries[0], 
                biweekly_summaries[1]
            )
            return monthly
        
        return None
