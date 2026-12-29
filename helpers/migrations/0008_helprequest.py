from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ('helpers', '0007_profilechange'),
    ]

    operations = [
        migrations.CreateModel(
            name='HelpRequest',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('category', models.CharField(choices=[('address_update', 'Address update'), ('profile_photo', 'Profile photo'), ('account_login', 'Account / login'), ('job_request', 'Job / request'), ('payment', 'Payment'), ('verification', 'Verification'), ('other', 'Other')], max_length=30)),
                ('subject', models.CharField(max_length=200)),
                ('problem', models.TextField()),
                ('status', models.CharField(choices=[('open', 'Open'), ('in_progress', 'In progress'), ('resolved', 'Resolved')], default='open', max_length=20)),
                ('admin_response', models.TextField(blank=True, default='')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('helper', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='help_requests', to='helpers.helper')),
            ],
            options={
                'ordering': ('-created_at',),
            },
        ),
    ]
