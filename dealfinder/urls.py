from django.urls import path

from . import views

urlpatterns = [
    path("", views.deals, name="deals"),
    path("<int:pk>/save/", views.toggle_saved, name="deal_save"),
    path("<int:pk>/delete/", views.delete_deal, name="deal_delete"),
    path("searches/<int:pk>/delete/", views.delete_search, name="search_delete"),
]
