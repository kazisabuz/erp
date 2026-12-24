from django.urls import path

from . import screen_views as v

app_name = "engine"

urlpatterns = [
    # every Screen of <app>/screen_defs.py (engine/screens.py)
    path("s/<slug:key>/", v.screen_list, name="screen_list"),
    path("s/<slug:key>/new/", v.screen_edit, name="screen_new"),
    path("s/<slug:key>/grid/", v.screen_grid, name="screen_grid"),
    path("s/<slug:key>/<int:pk>/", v.screen_edit, name="screen_edit"),
    path("s/<slug:key>/<int:pk>/delete/", v.screen_delete, name="screen_delete"),
    path("s/<slug:key>/<int:pk>/action/<slug:name>/", v.screen_action, name="screen_action"),
    path("s/<slug:key>/fill/<str:field>/", v.screen_fill, name="screen_fill"),
]
