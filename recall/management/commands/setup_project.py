from django.core.management.base import BaseCommand
from django.core.management import call_command
import os


class Command(BaseCommand):
    help = 'Set up the Tenex Recall Integration project'

    def handle(self, *args, **options):
        self.stdout.write(
            self.style.SUCCESS('Setting up Tenex Recall Integration project...')
        )
        
        # Create logs directory
        logs_dir = 'logs'
        if not os.path.exists(logs_dir):
            os.makedirs(logs_dir)
            self.stdout.write(
                self.style.SUCCESS(f'Created {logs_dir} directory')
            )
        
        # Run migrations
        self.stdout.write('Running database migrations...')
        call_command('makemigrations')
        call_command('migrate')
        
        # Collect static files (if needed)
        self.stdout.write('Collecting static files...')
        call_command('collectstatic', '--noinput')
        
        self.stdout.write(
            self.style.SUCCESS(
                '\nProject setup complete!\n\n'
                'Next steps:\n'
                '1. Copy .env.example to .env and configure your API keys\n'
                '2. Create a superuser: python manage.py createsuperuser\n'
                '3. Start Redis server: redis-server\n'
                '4. Start Celery worker: celery -A config worker -l info\n'
                '5. Start Celery beat: celery -A config beat -l info\n'
                '6. Start Django server: python manage.py runserver\n'
                '7. Visit http://localhost:8000/swagger/ for API documentation\n'
            )
        )
