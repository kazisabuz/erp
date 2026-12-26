from django.urls import path

from . import views

urlpatterns = [
    path("appauth-home/", views.appauth_home, name="appauth-home"),
    path("appauth-login", views.appauth_login, name="appauth-login"),
    path("appauth-report-submit/", views.appauth_report_submit, name="appauth-report-submit"),
    path("appauth-choice-appuserlist/", views.appauth_choice_appuserlist, name="appauth-choice-appuserlist"),
    path("appauth-choice-branchlist/", views.appauth_choice_branchlist, name="appauth-choice-branchlist"),
    path("appauth-choice-employeelist/", views.appauth_choice_employeelist, name="appauth-choice-employeelist"),
    path("delar-choice-centerlist", views.center_list, name="delar-choice-centerlist"),
    path("sales-choice-employeelist", views.appauth_choice_employeelist, name="sales-choice-employeelist"),
]
