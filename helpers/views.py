import mimetypes
from datetime import date
import json
import math
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import models
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404

from .forms import HelperProfileForm
from .models import Helper, ProfileChange, HelpRequest
from customers.models import Customer
from requests_app.forms import HelperToCustomerRequestForm
from requests_app.models import ServiceRequest


@login_required(login_url='/accounts/start/helper/')
def list_helpers(request):
	helper = Helper.objects.filter(username=request.user.get_username()).first()
	if (
		helper is None
		or helper.verification_status != Helper.VERIFICATION_STATUS_VERIFIED
	):
		return render(request, 'waiting.html')

	skills = [skill.strip() for skill in helper.skills.split(',') if skill.strip()]
	available_requests = ServiceRequest.objects.filter(
		status=ServiceRequest.STATUS_PENDING,
		helper__isnull=True,
		direction=ServiceRequest.DIRECTION_CUSTOMER_TO_HELPER,
	).exclude(rejected_by=helper).select_related('customer').order_by('-created_at')
	accepted_jobs = ServiceRequest.objects.filter(
		helper=helper,
		status=ServiceRequest.STATUS_ACCEPTED,
	).select_related('customer').order_by('preferred_date', '-created_at')
	recent_requests = list(available_requests[:8])
	upcoming_jobs = list(accepted_jobs[:5])
	for job in recent_requests + upcoming_jobs:
		job.whatsapp_number = ''.join(char for char in (job.customer_phone or '') if char.isdigit())
		try:
			job.customer_photo_available = bool(
				job.customer_photo
				and job.customer_photo.storage.exists(job.customer_photo.name)
			)
		except OSError:
			job.customer_photo_available = False

	return render(request, 'helpers/dashboard.html', {
		'helper': helper,
		'skills': skills,
		'work_time': helper.work_time,
		'work_days': helper.working_days,
		'food_preference': helper.food_pref,
		'work_preference': helper.work_pref,
		'experience': helper.experience,
		'recent_requests': recent_requests,
		'upcoming_jobs': upcoming_jobs,
		'pending_requests': available_requests.count(),
		'accepted_jobs': accepted_jobs.count(),
	})


@login_required(login_url='/accounts/start/helper/')
def helper_schedule(request):
	helper = Helper.objects.filter(
		username=request.user.get_username(),
		verification_status=Helper.VERIFICATION_STATUS_VERIFIED,
	).first()
	if helper is None:
		return render(request, 'waiting.html')

	week_days = [
		('Monday', 'Mon'),
		('Tuesday', 'Tue'),
		('Wednesday', 'Wed'),
		('Thursday', 'Thu'),
		('Friday', 'Fri'),
		('Saturday', 'Sat'),
		('Sunday', 'Sun'),
	]
	working_days = helper.working_days or []
	schedule_days = [
		{'name': name, 'short': short, 'active': name in working_days}
		for name, short in week_days
	]
	today = date.today()
	upcoming_jobs = ServiceRequest.objects.filter(
		helper=helper,
		status=ServiceRequest.STATUS_ACCEPTED,
	).filter(
		models.Q(preferred_date__gte=today) | models.Q(preferred_date__isnull=True)
	).select_related('customer').order_by('preferred_date', 'preferred_time', '-created_at')

	return render(request, 'helpers/schedule.html', {
		'helper': helper,
		'schedule_days': schedule_days,
		'upcoming_jobs': upcoming_jobs,
	})


@login_required(login_url='/accounts/start/helper/')
def helper_track_map(request):
	helper = Helper.objects.filter(
		username=request.user.get_username(),
		verification_status=Helper.VERIFICATION_STATUS_VERIFIED,
	).first()
	if helper is None:
		return render(request, 'waiting.html')

	accepted_jobs = ServiceRequest.objects.filter(
		helper=helper,
		status=ServiceRequest.STATUS_ACCEPTED,
	).select_related('customer').order_by('preferred_date', 'preferred_time', '-created_at')
	selected_job_id = request.GET.get('job_id')
	selected_job = accepted_jobs.filter(pk=selected_job_id).first() if selected_job_id else accepted_jobs.first()

	return render(request, 'helpers/track_map.html', {
		'helper': helper,
		'accepted_jobs': accepted_jobs,
		'selected_job': selected_job,
	})


def _nominatim_geocode(address):
	url = 'https://nominatim.openstreetmap.org/search?' + urlencode({
		'q': address,
		'format': 'jsonv2',
		'limit': 1,
		'countrycodes': 'in',
	})
	request = Request(url, headers={'User-Agent': 'HomeHelperFinder/1.0'})
	with urlopen(request, timeout=12) as response:
		results = json.loads(response.read().decode('utf-8'))
	if not results:
		raise ValueError('Address could not be geocoded.')
	return float(results[0]['lon']), float(results[0]['lat'])


def _straight_line_distance(origin, destination):
	lat1, lon1 = math.radians(origin[1]), math.radians(origin[0])
	lat2, lon2 = math.radians(destination[1]), math.radians(destination[0])
	dlat, dlon = lat2 - lat1, lon2 - lon1
	a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
	return 6371 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


@login_required(login_url='/accounts/start/helper/')
def helper_track_route(request):
	helper = Helper.objects.filter(
		username=request.user.get_username(),
		verification_status=Helper.VERIFICATION_STATUS_VERIFIED,
	).first()
	if helper is None:
		return JsonResponse({'error': 'Verified helper account required.'}, status=403)

	destination_address = request.GET.get('destination', '').strip()
	if not destination_address:
		return JsonResponse({'error': 'Customer destination is required.'}, status=400)

	try:
		origin_lng = request.GET.get('origin_lng')
		origin_lat = request.GET.get('origin_lat')
		if origin_lng is not None and origin_lat is not None:
			origin = (float(origin_lng), float(origin_lat))
		else:
			origin_address = request.GET.get('origin_address', '').strip() or helper.address
			origin = _nominatim_geocode(origin_address)
		destination = _nominatim_geocode(destination_address)

		route_url = (
			'https://router.project-osrm.org/route/v1/driving/'
			f'{origin[0]},{origin[1]};{destination[0]},{destination[1]}'
			'?overview=false&steps=false'
		)
		with urlopen(route_url, timeout=12) as response:
			route_data = json.loads(response.read().decode('utf-8'))
		if route_data.get('code') != 'Ok' or not route_data.get('routes'):
			raise ValueError('OSRM route was unavailable.')
		route = route_data['routes'][0]
		distance_km = route['distance'] / 1000
		duration_minutes = max(1, round(route['duration'] / 60))
		return JsonResponse({
			'distance_km': round(distance_km, 1),
			'duration_minutes': duration_minutes,
			'estimate_type': 'driving_route',
		})
	except (OSError, ValueError, KeyError, TypeError, UnicodeError, OverflowError) as error:
		try:
			if origin_lng is not None and origin_lat is not None:
				origin = (float(origin_lng), float(origin_lat))
			else:
				origin = _nominatim_geocode(
					request.GET.get('origin_address', '').strip() or helper.address
				)
			destination = _nominatim_geocode(destination_address)
			distance_km = _straight_line_distance(origin, destination)
			duration_minutes = max(1, round((distance_km / 30) * 60))
			return JsonResponse({
				'distance_km': round(distance_km, 1),
				'duration_minutes': duration_minutes,
				'estimate_type': 'straight_line',
				'warning': f'Driving route unavailable ({error}). Showing a straight-line estimate.',
			})
		except (OSError, ValueError, KeyError, TypeError, UnicodeError, OverflowError) as fallback_error:
			return JsonResponse({
				'error': f'Route unavailable: {error}. Estimate unavailable: {fallback_error}.',
			}, status=502)
@login_required(login_url='/accounts/start/helper/')
def helper_notifications(request):
	helper = Helper.objects.filter(
		username=request.user.get_username(),
		verification_status=Helper.VERIFICATION_STATUS_VERIFIED,
	).first()
	if helper is None:
		return render(request, 'waiting.html')

	pending_requests = ServiceRequest.objects.filter(
		status=ServiceRequest.STATUS_PENDING,
		direction=ServiceRequest.DIRECTION_CUSTOMER_TO_HELPER,
	).filter(models.Q(helper=helper) | models.Q(helper__isnull=True)).exclude(
		rejected_by=helper,
	).select_related('customer').order_by('-created_at')
	accepted_jobs = ServiceRequest.objects.filter(
		helper=helper,
		status=ServiceRequest.STATUS_ACCEPTED,
	).select_related('customer').order_by('-updated_at')
	customer_responses = ServiceRequest.objects.filter(
		helper=helper,
		direction=ServiceRequest.DIRECTION_HELPER_TO_CUSTOMER,
		status__in=[
			ServiceRequest.STATUS_ACCEPTED,
			ServiceRequest.STATUS_CANCELLED,
		],
	).select_related('customer').order_by('-updated_at')

	notifications = []
	for job in pending_requests:
		notifications.append({
			'key': f'pending-{job.pk}',
			'title': 'New customer request',
			'message': f'{job.customer_name} requested {job.get_service_type_display()}.',
			'time': job.created_at,
			'icon': 'fa-paper-plane',
			'link': 'helpers:jobs_requests',
		})
	for job in accepted_jobs:
		notifications.append({
			'key': f'accepted-{job.pk}',
			'title': 'Job accepted',
			'message': f'You accepted {job.customer_name}\'s {job.get_service_type_display()} request.',
			'time': job.updated_at,
			'icon': 'fa-circle-check',
			'link': 'helpers:schedule',
		})
	for job in customer_responses:
		accepted = job.status == ServiceRequest.STATUS_ACCEPTED
		notifications.append({
			'key': f'response-{job.pk}-{job.status}',
			'title': 'Customer accepted your request' if accepted else 'Customer rejected your request',
			'message': (
				f'{job.customer_name} accepted your {job.get_service_type_display()} request.'
				if accepted else
				f'{job.customer_name} rejected your {job.get_service_type_display()} request.'
			),
			'time': job.updated_at,
			'icon': 'fa-circle-check' if accepted else 'fa-circle-xmark',
			'link': 'helpers:jobs_requests',
		})
	if helper.verified_at:
		notifications.append({
			'key': f'verified-{helper.pk}-{helper.verified_at.timestamp()}',
			'title': 'Profile verified',
			'message': 'Your helper profile has been verified by an admin.',
			'time': helper.verified_at,
			'icon': 'fa-shield-halved',
			'link': 'helpers:profile',
		})

	notifications.sort(key=lambda item: item['time'], reverse=True)
	read_keys = set(request.session.get('helper_notification_read', []))
	for notification in notifications:
		notification['read'] = notification['key'] in read_keys
	unread_count = sum(not notification['read'] for notification in notifications)

	if request.method == 'POST':
		request.session['helper_notification_read'] = [item['key'] for item in notifications]
		request.session.modified = True
		return redirect('helpers:notifications')

	return render(request, 'helpers/notifications.html', {
		'helper': helper,
		'notifications': notifications,
		'unread_count': unread_count,
	})


@login_required(login_url='/accounts/start/helper/')
def helper_recent_activity(request):
	helper = Helper.objects.filter(
		username=request.user.get_username(),
		verification_status=Helper.VERIFICATION_STATUS_VERIFIED,
	).first()
	if helper is None:
		return render(request, 'waiting.html')

	activities = []
	profile_changes = ProfileChange.objects.filter(helper=helper).order_by('-changed_at')
	field_labels = {
		'name': 'Full name',
		'age': 'Age',
		'phone': 'Phone number',
		'gender': 'Gender',
		'address': 'Address',
		'pincode': 'Pincode',
		'marital_status': 'Marital status',
		'children': 'Children',
		'email': 'Email',
		'skills': 'Skills',
		'experience': 'Experience',
		'work_time': 'Work time',
		'working_days': 'Working days',
		'food_pref': 'Food preference',
		'work_pref': 'Work preference',
		'status': 'Availability status',
		'photo': 'Profile photo',
		'latest_photo': 'Latest photo',
		'aadhaar_front': 'Aadhaar front',
		'aadhaar_back': 'Aadhaar back',
	}
	for change in profile_changes:
		label = field_labels.get(change.field_name, change.field_name.replace('_', ' ').title())
		if change.field_name in {'photo', 'latest_photo', 'aadhaar_front', 'aadhaar_back'}:
			message = f'{label} was changed.'
		else:
			old_value = change.old_value or 'Not set'
			new_value = change.new_value or 'Not set'
			message = f'{label} changed from "{old_value}" to "{new_value}".'
		activities.append({
			'title': f'Updated profile: {label}',
			'message': message,
			'time': change.changed_at,
			'icon': 'fa-user-pen',
			'color': 'blue',
		})
	accepted_jobs = ServiceRequest.objects.filter(
		helper=helper,
		status=ServiceRequest.STATUS_ACCEPTED,
	).select_related('customer').order_by('-updated_at')
	for job in accepted_jobs:
		activities.append({
			'title': 'Accepted a customer request',
			'message': f'You accepted {job.customer_name}\'s {job.get_service_type_display()} request.',
			'time': job.updated_at,
			'icon': 'fa-circle-check',
			'color': 'green',
		})

	rejected_requests = ServiceRequest.objects.filter(
		status=ServiceRequest.STATUS_PENDING,
		direction=ServiceRequest.DIRECTION_CUSTOMER_TO_HELPER,
		rejected_by=helper,
	).select_related('customer').order_by('-created_at')
	for job in rejected_requests:
		activities.append({
			'title': 'Rejected a customer request',
			'message': f'You rejected {job.customer_name}\'s {job.get_service_type_display()} request.',
			'time': job.created_at,
			'icon': 'fa-circle-xmark',
			'color': 'red',
		})

	sent_requests = ServiceRequest.objects.filter(
		helper=helper,
		direction=ServiceRequest.DIRECTION_HELPER_TO_CUSTOMER,
	).select_related('customer').order_by('-created_at')
	for job in sent_requests:
		activities.append({
			'title': 'Sent a request to a customer',
			'message': f'You sent {job.customer_name} a {job.get_service_type_display()} request.',
			'time': job.created_at,
			'icon': 'fa-paper-plane',
			'color': 'blue',
		})

	customer_responses = ServiceRequest.objects.filter(
		helper=helper,
		direction=ServiceRequest.DIRECTION_HELPER_TO_CUSTOMER,
		status__in=[
			ServiceRequest.STATUS_ACCEPTED,
			ServiceRequest.STATUS_CANCELLED,
		],
	).select_related('customer').order_by('-updated_at')
	for job in customer_responses:
		accepted = job.status == ServiceRequest.STATUS_ACCEPTED
		activities.append({
			'title': 'Customer accepted your request' if accepted else 'Customer rejected your request',
			'message': (
				f'{job.customer_name} accepted your {job.get_service_type_display()} request.'
				if accepted else
				f'{job.customer_name} rejected your {job.get_service_type_display()} request.'
			),
			'time': job.updated_at,
			'icon': 'fa-circle-check' if accepted else 'fa-circle-xmark',
			'color': 'green' if accepted else 'red',
		})

	if helper.verified_at:
		activities.append({
			'title': 'Profile verified',
			'message': 'An admin verified your helper profile.',
			'time': helper.verified_at,
			'icon': 'fa-shield-halved',
			'color': 'green',
		})

	activities.sort(key=lambda item: item['time'], reverse=True)
	return render(request, 'helpers/recent_activity.html', {
		'helper': helper,
		'activities': activities,
	})


@login_required(login_url='/accounts/start/helper/')
def helper_help_center(request):
	helper = Helper.objects.filter(
		username=request.user.get_username(),
		verification_status=Helper.VERIFICATION_STATUS_VERIFIED,
	).first()
	if helper is None:
		return render(request, 'waiting.html')

	if request.method == 'POST':
		category = request.POST.get('category', '').strip()
		subject = request.POST.get('subject', '').strip()
		problem = request.POST.get('problem', '').strip()
		valid_categories = {value for value, _ in HelpRequest.CATEGORY_CHOICES}
		if category not in valid_categories or not subject or not problem:
			messages.error(request, 'Please choose a category and enter a subject and problem.')
		else:
			HelpRequest.objects.create(
				helper=helper,
				category=category,
				subject=subject,
				problem=problem,
			)
			messages.success(request, 'Your help request was sent to the admin team.')
			return redirect('helpers:help_center')

	help_requests = HelpRequest.objects.filter(helper=helper).order_by('-created_at')
	return render(request, 'helpers/help_center.html', {
		'helper': helper,
		'categories': HelpRequest.CATEGORY_CHOICES,
		'help_requests': help_requests,
	})


@login_required(login_url='/accounts/start/customer/')
def browse_helpers(request):
	if Helper.objects.filter(username=request.user.get_username()).exists():
		return redirect('helpers:list')
	customer = Customer.objects.filter(username=request.user.get_username()).first()
	if (
		customer is None
		or customer.verification_status != Customer.VERIFICATION_STATUS_VERIFIED
	):
		return render(request, 'waiting.html', {'waiting_type': 'customer'})
	helpers = Helper.objects.filter(
		verification_status=Helper.VERIFICATION_STATUS_VERIFIED,
	).order_by('name')
	return render(request, 'helpers/browse.html', {'helpers': helpers})


@login_required(login_url='/accounts/start/helper/')
def jobs_and_requests(request):
	helper = Helper.objects.filter(
		username=request.user.get_username(),
		verification_status=Helper.VERIFICATION_STATUS_VERIFIED,
	).first()
	if helper is None:
		return render(request, 'waiting.html')

	requested_for_me = ServiceRequest.objects.filter(
		status=ServiceRequest.STATUS_PENDING,
		direction=ServiceRequest.DIRECTION_CUSTOMER_TO_HELPER,
	).filter(models.Q(helper=helper) | models.Q(helper__isnull=True)).exclude(
		rejected_by=helper,
	).select_related('customer').order_by('-created_at')
	customers = Customer.objects.all().order_by('name')
	return render(request, 'helpers/jobs_requests.html', {
		'helper': helper,
		'customers': customers,
		'requested_for_me': requested_for_me,
	})


@login_required(login_url='/accounts/start/helper/')
def send_request_to_customer(request, customer_username):
	helper = Helper.objects.filter(
		username=request.user.get_username(),
		verification_status=Helper.VERIFICATION_STATUS_VERIFIED,
	).first()
	if helper is None:
		return render(request, 'waiting.html')
	customer = get_object_or_404(Customer, username=customer_username)
	customer_user = User.objects.filter(username=customer.username).first()
	if customer_user is None:
		customer_user = User.objects.create(
			username=customer.username,
			password=customer.password,
		)

	if request.method == 'POST':
		form = HelperToCustomerRequestForm(request.POST)
		if form.is_valid():
			service_request = form.save(commit=False)
			service_request.customer = customer_user
			service_request.helper = helper
			service_request.direction = ServiceRequest.DIRECTION_HELPER_TO_CUSTOMER
			service_request.customer_name = customer.name
			service_request.customer_phone = customer.phone
			service_request.customer_photo = customer.photo.name if customer.photo else ''
			service_request.address = customer.address
			service_request.save()
			messages.success(request, f'Request sent to {customer.name}.')
			return redirect('helpers:jobs_requests')
	else:
		form = HelperToCustomerRequestForm()
	return render(request, 'helpers/send_request.html', {
		'helper': helper,
		'customer': customer,
		'form': form,
	})


@login_required(login_url='/accounts/start/helper/')
def helper_profile(request):
	helper = Helper.objects.filter(username=request.user.get_username()).first()
	if (
		helper is None
		or helper.verification_status != Helper.VERIFICATION_STATUS_VERIFIED
	):
		return render(request, 'waiting.html')

	if request.method == 'POST':
		form = HelperProfileForm(request.POST, request.FILES, instance=helper)
		if form.is_valid():
			form.save()
			messages.success(request, 'Your profile has been updated.')
			return redirect('helpers:profile')
	else:
		form = HelperProfileForm(instance=helper)

	try:
		photo_available = bool(helper.photo and helper.photo.storage.exists(helper.photo.name))
	except OSError:
		photo_available = False

	return render(request, 'helpers/profile.html', {
		'helper': helper,
		'form': form,
		'photo_available': photo_available,
	})


@login_required(login_url='/accounts/start/helper/')
def profile_photo(request):
	helper = Helper.objects.filter(
		username=request.user.get_username(),
		verification_status=Helper.VERIFICATION_STATUS_VERIFIED,
	).first()
	if helper is None or not helper.photo:
		raise Http404

	try:
		photo_file = helper.photo.open('rb')
	except (FileNotFoundError, OSError):
		raise Http404

	return FileResponse(
		photo_file,
		content_type=mimetypes.guess_type(helper.photo.name)[0] or 'application/octet-stream',
	)
