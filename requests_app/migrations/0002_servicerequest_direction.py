from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('requests_app', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='servicerequest',
            name='direction',
            field=models.CharField(
                choices=[
                    ('customer_to_helper', 'Customer to helper'),
                    ('helper_to_customer', 'Helper to customer'),
                ],
                default='customer_to_helper',
                max_length=20,
            ),
        ),
    ]
