"""
Management command to generate hierarchical meeting summaries
"""
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from llm_summary.hierarchical_summarization import HierarchicalSummarizationService

class Command(BaseCommand):
    help = 'Generate hierarchical meeting summaries (weekly, bi-weekly, monthly)'

    def add_arguments(self, parser):
        parser.add_argument(
            '--weeks',
            type=int,
            default=4,
            help='Number of weeks to process (default: 4)'
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Force regeneration of existing summaries'
        )

    def handle(self, *args, **options):
        self.stdout.write('🔄 Starting hierarchical summarization...')
        
        service = HierarchicalSummarizationService()
        
        try:
            # Generate hierarchical summaries
            result = service.auto_generate_hierarchical_summaries()
            
            if result:
                self.stdout.write(
                    self.style.SUCCESS('✅ Hierarchical summaries generated successfully!')
                )
            else:
                self.stdout.write(
                    self.style.WARNING('⚠️ No summaries could be generated')
                )
                
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'❌ Error generating summaries: {e}')
            )
