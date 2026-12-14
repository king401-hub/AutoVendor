from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import AdvertForm, SearchForm
from .models import Deal, Search
from .services import add_messages, messages_from_text, rescore

MAX_SEARCHES = 20


@login_required
def deals(request):
    advert_form, search_form = AdvertForm(), SearchForm()
    if request.method == "POST" and request.POST.get("action") == "advert":
        advert_form = AdvertForm(request.POST, request.FILES)
        if advert_form.is_valid():
            data = advert_form.cleaned_data
            if "chat_text" in data:
                items = messages_from_text(data["chat_text"], data["group"])
            else:
                items = messages_from_text(data["text"])
            messages.success(request, _describe(add_messages(request.user, items)))
            return redirect("deals")
    elif request.method == "POST" and request.POST.get("action") == "search":
        search_form = SearchForm(request.POST)
        if Search.objects.filter(user=request.user).count() >= MAX_SEARCHES:
            messages.error(request, "You already have 20 searches. Delete one first.")
        elif search_form.is_valid():
            search = search_form.save(commit=False)
            search.user = request.user
            search.save()
            rescore(request.user)
            messages.success(request, f'Search "{search.name}" saved.')
            return redirect("deals")

    show = request.GET.get("show", "all")
    found = Deal.objects.filter(user=request.user).select_related("search", "duplicate_of")
    if show == "saved":
        found = found.filter(saved=True)
    elif show == "matches":
        found = found.filter(score__gte=60, coverage__gte=0.5)
    return render(request, "dealfinder/deals.html", {
        "deals": found[:200], "show": show, "advert_form": advert_form, "search_form": search_form,
        "searches": Search.objects.filter(user=request.user),
    })


def _describe(s):
    if s.added == 0 and s.reposts == 0:
        if s.already:
            return "Nothing new: you added that already."
        return "No car for sale was found in that text."
    parts = [f"{s.added} new car{'' if s.added == 1 else 's'}", f"{s.matches} matching your searches"]
    if s.reposts:
        parts.append(f"{s.reposts} repost{'' if s.reposts == 1 else 's'} folded in")
    if s.not_adverts:
        parts.append(f"{s.not_adverts} other message{'' if s.not_adverts == 1 else 's'} ignored")
    return ", ".join(parts) + "."


@login_required
@require_POST
def toggle_saved(request, pk):
    deal = get_object_or_404(Deal, pk=pk, user=request.user)
    deal.saved = not deal.saved
    deal.save(update_fields=["saved"])
    return redirect("deals")


@login_required
@require_POST
def delete_deal(request, pk):
    get_object_or_404(Deal, pk=pk, user=request.user).delete()
    return redirect("deals")


@login_required
@require_POST
def delete_search(request, pk):
    get_object_or_404(Search, pk=pk, user=request.user).delete()
    rescore(request.user)
    return redirect("deals")
