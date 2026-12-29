from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.contrib import messages
from .models import Customer
from requests_app.models import ServiceRequest
from helpers.models import Helper


@login_required(login_url='/accounts/start/customer/')
def dashboard(request):
    customer = Customer.objects.filter(username=request.user.get_username()).first()
    if (
        customer is None
        or customer.verification_status != Customer.VERIFICATION_STATUS_VERIFIED
    ):
        return render(request, 'waiting.html', {'waiting_type': 'customer'})
    requests = ServiceRequest.objects.filter(
        customer=request.user,
    ).select_related('helper').order_by('-created_at')
    return render(request, 'customers/dashboard.html', {
        'customer': customer,
        'display_name': customer.name if customer else request.user.get_username(),
        'pending_requests': requests.filter(status=ServiceRequest.STATUS_PENDING).count(),
        'accepted_requests': requests.filter(status=ServiceRequest.STATUS_ACCEPTED).count(),
        'recent_requests': requests[:5],
        'accepted_helpers': requests.filter(
            status=ServiceRequest.STATUS_ACCEPTED,
            helper__isnull=False,
        )[:5],
    })


@login_required(login_url='/accounts/start/customer/')
def view_helpers(request):
    customer = Customer.objects.filter(username=request.user.get_username()).first()
    if (
        customer is None
        or customer.verification_status != Customer.VERIFICATION_STATUS_VERIFIED
    ):
        return render(request, 'waiting.html', {'waiting_type': 'customer'})
    helpers = Helper.objects.filter(
        verification_status=Helper.VERIFICATION_STATUS_VERIFIED,
    ).order_by('name')
    return render(request, 'customers/view.html', {'helpers': helpers})


def register_customer_view(request):
    if request.method == 'POST':
        try:
            name = request.POST.get('name')
            occupation = request.POST.get('occupation')
            age = request.POST.get('age')
            phone = request.POST.get('phone')
            gender = request.POST.get('gender')
            pincode = request.POST.get('pincode')
            address = request.POST.get('address')
            marital_status = request.POST.get('marital_status')
            children = request.POST.get('children', 0)
            email = request.POST.get('email')
            username = request.POST.get('username')
            password = request.POST.get('password')

            # Check if username or phone already exists
            if Customer.objects.filter(username=username).exists():
                messages.error(request, 'Username already taken. Please choose another.')
                return render(request, 'accounts/create_customer.html')

            if Customer.objects.filter(phone=phone).exists():
                messages.error(request, 'Phone number already registered.')
                return render(request, 'accounts/create_customer.html')

            # Create customer instance
            customer = Customer(
                name=name,
                occupation=occupation,
                age=age,
                phone=phone,
                gender=gender,
                pincode=pincode,
                address=address,
                marital_status=marital_status,
                children=children,
                email=email,
                username=username,
                photo=request.FILES.get('photo'),
                latest_photo=request.FILES.get('latest_photo'),
                aadhaar_front=request.FILES.get('aadhaar_front'),
                aadhaar_back=request.FILES.get('aadhaar_back'),
            )
            customer.set_password(password)
            customer.save()

            messages.success(request, 'Account created successfully! You can now log in.')
            return redirect('/')  # Change this to your login or dashboard route later
            
        except Exception as e:
            messages.error(request, f'An error occurred: {str(e)}')

    return render(request, 'accounts/create_customer.html')
