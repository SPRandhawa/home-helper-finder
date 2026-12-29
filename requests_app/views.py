from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import models, transaction
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from helpers.models import Helper
from customers.models import Customer

from .forms import ServiceRequestForm
from .models import ServiceRequest


def _verified_helper_for(user):
    return Helper.objects.filter(
        username=user.get_username(),
        verification_status=Helper.VERIFICATION_STATUS_VERIFIED,
    ).first()


@login_required(login_url='/accounts/start/customer/')
def request_list(request):
    customer = Customer.objects.filter(username=request.user.get_username()).first()
    if customer is None and Helper.objects.filter(username=request.user.get_username()).exists():
        return HttpResponseForbidden('Helper accounts should use the helper dashboard.')
    if customer is not None and customer.verification_status != Customer.VERIFICATION_STATUS_VERIFIED:
        return render(request, 'waiting.html', {'waiting_type': 'customer'})
    requests = ServiceRequest.objects.filter(customer=request.user).select_related('helper')
    return render(request, 'requests_app/list.html', {'service_requests': requests})


@login_required(login_url='/accounts/start/customer/')
def create_request(request):
    customer = Customer.objects.filter(username=request.user.get_username()).first()
    if customer is None and Helper.objects.filter(username=request.user.get_username()).exists():
        return HttpResponseForbidden('Only customer accounts can create service requests.')
    if customer is None:
        return render(request, 'waiting.html', {'waiting_type': 'customer'})
    if customer.verification_status != Customer.VERIFICATION_STATUS_VERIFIED:
        return render(request, 'waiting.html', {'waiting_type': 'customer'})

    helper_id = request.GET.get('helper_id')
    target_helper = None
    if helper_id:
        target_helper = get_object_or_404(
            Helper,
            pk=helper_id,
            verification_status=Helper.VERIFICATION_STATUS_VERIFIED,
        )

    if request.method == 'POST':
        helper_id = request.POST.get('helper_id')
        if helper_id:
            target_helper = get_object_or_404(
                Helper,
                pk=helper_id,
                verification_status=Helper.VERIFICATION_STATUS_VERIFIED,
            )
        form = ServiceRequestForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            service_request = form.save(commit=False)
            service_request.customer = request.user
            service_request.helper = target_helper
            service_request.direction = ServiceRequest.DIRECTION_CUSTOMER_TO_HELPER
            service_request.save()
            if target_helper:
                messages.success(request, f'Your request was sent to {target_helper.name}.')
            else:
                messages.success(request, 'Your request was sent to available helpers.')
            return redirect('requests:list')
    else:
        form = ServiceRequestForm(user=request.user)

    return render(request, 'requests_app/create.html', {
        'form': form,
        'target_helper': target_helper,
    })


@login_required(login_url='/accounts/start/helper/')
@require_POST
def decide_request(request, request_id, decision):
    helper = _verified_helper_for(request.user)
    if helper is None:
        return HttpResponseForbidden('A verified helper account is required.')
    if decision not in {'accept', 'reject'}:
        return HttpResponseForbidden('Invalid request action.')

    service_request = get_object_or_404(
        ServiceRequest,
        pk=request_id,
        status=ServiceRequest.STATUS_PENDING,
        direction=ServiceRequest.DIRECTION_CUSTOMER_TO_HELPER,
    )
    if service_request.helper_id and service_request.helper_id != helper.pk:
        return HttpResponseForbidden('This request was sent to another helper.')
    if service_request.helper_id is None:
        service_request = service_request.__class__.objects.filter(
            pk=service_request.pk,
        ).exclude(rejected_by=helper).first()
        if service_request is None:
            return redirect('helpers:list')

    if decision == 'accept':
        with transaction.atomic():
            claimed = ServiceRequest.objects.filter(
                pk=service_request.pk,
                status=ServiceRequest.STATUS_PENDING,
                direction=ServiceRequest.DIRECTION_CUSTOMER_TO_HELPER,
            ).filter(
                models.Q(helper=helper) | models.Q(helper__isnull=True)
            ).update(helper=helper, status=ServiceRequest.STATUS_ACCEPTED)
        if claimed:
            messages.success(request, 'You accepted this job request.')
        else:
            messages.warning(request, 'Another helper has already accepted this request.')
    else:
        if service_request.helper_id:
            service_request.status = ServiceRequest.STATUS_CANCELLED
            service_request.save(update_fields=['status', 'updated_at'])
        else:
            service_request.rejected_by.add(helper)
        messages.info(request, 'This request was removed from your available jobs.')

    return redirect('helpers:list')


@login_required(login_url='/accounts/start/customer/')
@require_POST
def customer_decide_request(request, request_id, decision):
    customer = Customer.objects.filter(username=request.user.get_username()).first()
    if customer is None and Helper.objects.filter(username=request.user.get_username()).exists():
        return HttpResponseForbidden('Helper accounts cannot decide customer requests.')
    if customer is None or customer.verification_status != Customer.VERIFICATION_STATUS_VERIFIED:
        return render(request, 'waiting.html', {'waiting_type': 'customer'})
    if decision not in {'accept', 'reject'}:
        return HttpResponseForbidden('Invalid request action.')

    service_request = get_object_or_404(
        ServiceRequest,
        pk=request_id,
        customer=request.user,
        status=ServiceRequest.STATUS_PENDING,
        direction=ServiceRequest.DIRECTION_HELPER_TO_CUSTOMER,
    )
    if decision == 'accept':
        service_request.status = ServiceRequest.STATUS_ACCEPTED
        service_request.save(update_fields=['status', 'updated_at'])
        messages.success(request, f'You accepted {service_request.helper.name}\'s request.')
    else:
        service_request.status = ServiceRequest.STATUS_CANCELLED
        service_request.save(update_fields=['status', 'updated_at'])
        messages.info(request, 'You rejected this helper request.')
    return redirect('requests:list')
