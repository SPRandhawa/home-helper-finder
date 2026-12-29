from django.db import models
from django.contrib.auth.hashers import make_password, check_password

class Customer(models.Model):
    VERIFICATION_STATUS_PENDING = 'pending'
    VERIFICATION_STATUS_VERIFIED = 'verified'
    VERIFICATION_STATUS_REJECTED = 'rejected'

    VERIFICATION_CHOICES = [
        (VERIFICATION_STATUS_PENDING, 'Pending'),
        (VERIFICATION_STATUS_VERIFIED, 'Verified'),
        (VERIFICATION_STATUS_REJECTED, 'Rejected'),
    ]
    GENDER_CHOICES = [
        ('male', 'Male'),
        ('female', 'Female'),
        ('other', 'Other'),
    ]

    name = models.CharField(max_length=100)
    occupation = models.CharField(max_length=100)
    age = models.PositiveIntegerField()
    phone = models.CharField(max_length=15, unique=True)
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES)
    pincode = models.CharField(max_length=10)
    address = models.TextField()
    marital_status = models.CharField(max_length=20)
    children = models.PositiveIntegerField(default=0)
    email = models.EmailField(blank=True, null=True)

    # Documents & Photos
    photo = models.ImageField(upload_to='customers/photos/')
    latest_photo = models.ImageField(upload_to='customers/latest_photos/')
    aadhaar_front = models.ImageField(upload_to='customers/documents/')
    aadhaar_back = models.ImageField(upload_to='customers/documents/')

    # Login Details
    username = models.CharField(max_length=100, unique=True)
    password = models.CharField(max_length=128)
    verification_status = models.CharField(
        max_length=30,
        choices=VERIFICATION_CHOICES,
        default=VERIFICATION_STATUS_PENDING,
    )
    verified_by = models.CharField(max_length=100, blank=True, null=True)
    verified_at = models.DateTimeField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def set_password(self, raw_password):
        self.password = make_password(raw_password)

    def check_password(self, raw_password):
        return check_password(raw_password, self.password)

    def __str__(self):
        return f"{self.name} ({self.occupation})"
