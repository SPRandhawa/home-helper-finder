from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render

from helpers.models import Helper
from customers.models import Customer


DESTINATIONS = {
	'customer': 'customers:dashboard',
	'helper': 'helpers:list',
}


def _destination_data(destination):
	if destination not in DESTINATIONS:
		return None
	return {
		'name': 'Customer Space' if destination == 'customer' else 'Helper Space',
		'url': DESTINATIONS[destination],
	}


def start(request, destination):
	destination_data = _destination_data(destination)
	if destination_data is None:
		return redirect('pages:home')
	if request.user.is_authenticated:
		return redirect(destination_data['url'])
	return render(request, 'accounts/start.html', {
		'destination': destination,
		'destination_name': destination_data['name'],
	})


def login_view(request, destination):
	destination_data = _destination_data(destination)
	if destination_data is None:
		return redirect('pages:home')

	form = AuthenticationForm(request, data=request.POST or None)
	if request.method == 'POST' and form.is_valid():
		user = form.get_user()
		login(request, user)

		if destination == 'helper':
			helper = Helper.objects.filter(username=user.username).first()
			if (
				helper is None
				or helper.verification_status != Helper.VERIFICATION_STATUS_VERIFIED
			):
				return render(request, 'waiting.html')
			return redirect(DESTINATIONS[destination])

		if destination == 'customer':
			customer = Customer.objects.filter(username=user.username).first()
			if (
				customer is None
				or customer.verification_status != Customer.VERIFICATION_STATUS_VERIFIED
			):
				return render(request, 'waiting.html', {
					'waiting_type': 'customer',
				})
			return redirect(destination_data['url'])

		return redirect(destination_data['url'])

	return render(request, 'accounts/login.html', {
		'form': form,
		'destination': destination,
		'destination_name': destination_data['name'],
	})


def terms_consent(request, destination):
	destination_data = _destination_data(destination)
	if destination_data is None:
		return redirect('pages:home')
	if request.method == 'POST' and request.POST.get('terms_agreement') == 'on':
		request.session[f'signup_consent_{destination}'] = True
		return redirect('accounts:create_account', destination=destination)
	return render(request, 'accounts/consent.html', {
		'auth_flow': True,
		'destination': destination,
		'destination_name': destination_data['name'],
		'consent_error': request.method == 'POST',
	})


def create_account(request, destination):
	destination_data = _destination_data(destination)
	if destination_data is None:
		return redirect('pages:home')
	if not request.session.get(f'signup_consent_{destination}'):
		return redirect('accounts:terms_consent', destination=destination)

	form = UserCreationForm(
		request.POST if request.method == 'POST' and destination == 'customer' and 'password' not in request.POST else None
	)
	if request.method == 'POST' and destination == 'customer':
		if 'password' in request.POST:
			username = request.POST.get('username', '').strip()
			password = request.POST.get('password', '')
			if not username or not password:
				return render(request, 'accounts/create_customer.html', {
					'error': 'Username and password are required.',
				})
			if User.objects.filter(username=username).exists() or Customer.objects.filter(username=username).exists():
				return render(request, 'accounts/create_customer.html', {
					'error': 'User already exists. Please choose another username.',
				})
			if Customer.objects.filter(phone=request.POST.get('phone', '')).exists():
				return render(request, 'accounts/create_customer.html', {
					'error': 'Phone number already registered.',
				})
			try:
				with transaction.atomic():
					user = User.objects.create_user(username=username, password=password)
					customer = Customer(
						name=request.POST.get('name', ''),
						occupation=request.POST.get('occupation', ''),
						age=int(request.POST.get('age', 0) or 0),
						phone=request.POST.get('phone', ''),
						gender=request.POST.get('gender', ''),
						pincode=request.POST.get('pincode', ''),
						address=request.POST.get('address', ''),
						marital_status=request.POST.get('marital_status', ''),
						children=int(request.POST.get('children', 0) or 0),
						email=request.POST.get('email') or '',
						username=username,
						photo=request.FILES.get('photo'),
						latest_photo=request.FILES.get('latest_photo'),
						aadhaar_front=request.FILES.get('aadhaar_front'),
						aadhaar_back=request.FILES.get('aadhaar_back'),
					)
					customer.set_password(password)
					customer.save()
				login(request, user)
				request.session.pop(f'signup_consent_{destination}', None)
				return redirect(destination_data['url'])
			except (IntegrityError, ValueError):
				return render(request, 'accounts/create_customer.html', {
					'error': 'Please check the details and try again.',
				})
		if form.is_valid():
			user = form.save()
			Customer.objects.create(
				name=user.get_username(),
				occupation='',
				age=0,
				phone=f'auth-{user.pk}',
				gender='other',
				pincode='',
				address='',
				marital_status='',
				children=0,
				username=user.get_username(),
				password=user.password,
			)
			login(request, user)
			request.session.pop(f'signup_consent_{destination}', None)
			return redirect(destination_data['url'])
		return render(request, 'accounts/create_customer.html', {'form': form})

	if request.method == 'POST' and destination == 'helper':
		username = request.POST.get('username', '').strip()
		if Helper.objects.filter(username=username).exists():
			return render(request, f'accounts/create_{destination}.html', {
				'error': 'User already exists. Please choose another username.'
			})
		if User.objects.filter(username=username).exists():
			return render(request, f'accounts/create_{destination}.html', {
				'error': 'User already exists. Please choose another username.'
			})

		password = request.POST.get('password', '')
		try:
			with transaction.atomic():
				user = User.objects.create_user(username=username, password=password)
				Helper.objects.create(
					name=request.POST.get('name', ''),
					age=int(request.POST.get('age', 0) or 0),
					phone=request.POST.get('phone', ''),
					gender=request.POST.get('gender', ''),
					address=request.POST.get('address', ''),
					pincode=request.POST.get('pincode', ''),
					marital_status=request.POST.get('marital_status', ''),
					children=int(request.POST.get('children', 0) or 0),
					email=request.POST.get('email') or '',
					skills=', '.join(
						skill.strip()
						for value in request.POST.getlist('skills')
						for skill in value.split(',')
						if skill.strip()
					),
					experience=request.POST.get('experience', '').strip(),
					work_time=request.POST.get('work_time', ''),
					working_days=request.POST.getlist('working_days'),
					food_pref=request.POST.get('food_pref', ''),
					work_pref=request.POST.get('work_pref', ''),
					status=request.POST.get('status') or 'Available',
					username=username,
					password=user.password,
					approved=False,
					photo=request.FILES.get('photo'),
					latest_photo=request.FILES.get('latest_photo'),
					aadhaar_front=request.FILES.get('aadhaar_front'),
					aadhaar_back=request.FILES.get('aadhaar_back'),
				)
			return render(request, 'waiting.html')
		except IntegrityError:
			return render(request, f'accounts/create_{destination}.html', {
				'error': 'User already exists. Please choose another username.'
			})

	context = {'form': form} if destination == 'customer' else {}
	return render(request, f'accounts/create_{destination}.html', context)

@login_required(login_url='/accounts/start/customer/')
def dashboard(request):
	customer = Customer.objects.filter(username=request.user.get_username()).first()
	if customer is not None:
		actions = [
			{'label': 'Find helpers', 'url_name': 'helpers:browse'},
			{'label': 'View helpers', 'url_name': 'customers:view'},
			{'label': 'View requests', 'url_name': 'requests:list'},
		]
	else:
		actions = [
			{'label': 'Find helpers', 'url_name': 'helpers:list'},
			{'label': 'View requests', 'url_name': 'requests:list'},
		]
	return render(request, 'app_dashboard.html', {
		'active_page': 'accounts',
		'eyebrow': 'Your account',
		'heading': 'Welcome to your account',
		'intro': 'Manage your profile and choose how you use Home Helper Finder.',
		'actions': actions,
	})
