from django.db import models
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver


class Helper(models.Model):
    VERIFICATION_STATUS_PENDING = 'pending'
    VERIFICATION_STATUS_VERIFIED = 'verified'
    VERIFICATION_STATUS_REJECTED = 'rejected'

    VERIFICATION_CHOICES = [
        (VERIFICATION_STATUS_PENDING, 'Pending'),
        (VERIFICATION_STATUS_VERIFIED, 'Verified'),
        (VERIFICATION_STATUS_REJECTED, 'Rejected'),
    ]

    name = models.CharField(max_length=200)
    age = models.IntegerField()
    phone = models.CharField(max_length=50)
    gender = models.CharField(max_length=50)
    address = models.TextField()
    pincode = models.CharField(max_length=20, blank=True, null=True)
    marital_status = models.CharField(max_length=50)
    children = models.IntegerField()
    email = models.EmailField(blank=True, null=True)
    skills = models.TextField()
    experience = models.CharField(max_length=100, blank=True, default='')
    work_time = models.CharField(max_length=100)
    working_days = models.JSONField(default=list, blank=True)
    food_pref = models.CharField(max_length=50)
    work_pref = models.CharField(max_length=100)
    status = models.CharField(max_length=50, blank=True, null=True)
    username = models.CharField(max_length=150, unique=True)
    password = models.CharField(max_length=128)
    approved = models.BooleanField(default=False)

    photo = models.ImageField(upload_to='helpers/photos/', blank=True, null=True)
    latest_photo = models.ImageField(upload_to='helpers/latest_photos/', blank=True, null=True)
    aadhaar_front = models.ImageField(upload_to='helpers/aadhaar/', blank=True, null=True)
    aadhaar_back = models.ImageField(upload_to='helpers/aadhaar/', blank=True, null=True)

    verification_status = models.CharField(
        max_length=30,
        choices=VERIFICATION_CHOICES,
        default=VERIFICATION_STATUS_PENDING,
    )
    verification_notes = models.TextField(blank=True, default='')
    verified_by = models.CharField(max_length=100, blank=True, null=True)
    verified_at = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return self.name


class ProfileChange(models.Model):
    helper = models.ForeignKey(
        Helper,
        on_delete=models.CASCADE,
        related_name='profile_changes',
    )


class HelpRequest(models.Model):
    STATUS_OPEN = 'open'
    STATUS_IN_PROGRESS = 'in_progress'
    STATUS_RESOLVED = 'resolved'

    CATEGORY_CHOICES = [
        ('address_update', 'Address update'),
        ('profile_photo', 'Profile photo'),
        ('account_login', 'Account / login'),
        ('job_request', 'Job / request'),
        ('payment', 'Payment'),
        ('verification', 'Verification'),
        ('other', 'Other'),
    ]
    STATUS_CHOICES = [
        (STATUS_OPEN, 'Open'),
        (STATUS_IN_PROGRESS, 'In progress'),
        (STATUS_RESOLVED, 'Resolved'),
    ]

    helper = models.ForeignKey(
        Helper,
        on_delete=models.CASCADE,
        related_name='help_requests',
    )
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES)
    subject = models.CharField(max_length=200)
    problem = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_OPEN,
    )
    admin_response = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-created_at',)

    def __str__(self):
        return f'{self.helper.name}: {self.subject}'
    field_name = models.CharField(max_length=100)
    old_value = models.TextField(blank=True)
    new_value = models.TextField(blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-changed_at',)


PROFILE_AUDIT_FIELDS = (
    'name', 'age', 'phone', 'gender', 'address', 'pincode',
    'marital_status', 'children', 'email', 'skills', 'experience',
    'work_time', 'working_days', 'food_pref', 'work_pref', 'status',
    'photo', 'latest_photo', 'aadhaar_front', 'aadhaar_back',
)


def _audit_value(value):
    if value is None or value == '':
        return ''
    if isinstance(value, (list, dict)):
        return str(value)
    return str(value)


@receiver(pre_save, sender=Helper)
def capture_helper_old_values(sender, instance, **kwargs):
    instance._profile_audit_old_values = {}
    if instance.pk:
        old_values = sender.objects.filter(pk=instance.pk).values(*PROFILE_AUDIT_FIELDS).first()
        if old_values:
            instance._profile_audit_old_values = old_values


@receiver(post_save, sender=Helper)
def record_helper_profile_changes(sender, instance, created, **kwargs):
    if created:
        return
    old_values = getattr(instance, '_profile_audit_old_values', {})
    if not old_values:
        return
    for field_name in PROFILE_AUDIT_FIELDS:
        old_value = _audit_value(old_values.get(field_name))
        new_value = _audit_value(getattr(instance, field_name))
        if old_value != new_value:
            ProfileChange.objects.create(
                helper=instance,
                field_name=field_name,
                old_value=old_value,
                new_value=new_value,
            )
