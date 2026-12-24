from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

AUDIT = [
    ("created_on", models.DateTimeField(blank=True, editable=False, null=True)),
    ("created_by", models.CharField(blank=True, editable=False, max_length=50, null=True)),
    ("ip_address", models.GenericIPAddressField(blank=True, editable=False, null=True)),
]


def ID():
    return ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID"))


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL), ("auth", "0012_alter_user_first_name_max_length")]

    operations = [
        migrations.CreateModel(
            name="ErpLink",
            fields=[ID(), ("erp_user_id", models.BigIntegerField(unique=True)),
                    ("emp_id", models.BigIntegerField(blank=True, null=True)),
                    ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="erp_link",
                                                  to=settings.AUTH_USER_MODEL))] + AUDIT,
            options={"db_table": "core_erp_link"},
        ),
        migrations.CreateModel(
            name="RoleRight",
            fields=[ID(), ("key", models.CharField(max_length=120)),
                    ("can_view", models.BooleanField(default=False)), ("can_add", models.BooleanField(default=False)),
                    ("can_edit", models.BooleanField(default=False)), ("can_delete", models.BooleanField(default=False)),
                    ("group", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="rights",
                                                to="auth.group"))] + AUDIT,
            options={"db_table": "core_role_right", "unique_together": {("group", "key")}},
        ),
        migrations.CreateModel(
            name="AppSetting",
            fields=[ID(), ("key", models.CharField(max_length=50, unique=True)),
                    ("value", models.CharField(blank=True, default="", max_length=200))] + AUDIT,
            options={"db_table": "core_app_setting"},
        ),
        migrations.CreateModel(
            name="AppImage",
            fields=[ID(), ("key", models.CharField(max_length=50, unique=True)), ("data", models.BinaryField()),
                    ("content_type", models.CharField(blank=True, default="", max_length=50)),
                    ("name", models.CharField(blank=True, default="", max_length=150))] + AUDIT,
            options={"db_table": "core_app_image"},
        ),
    ]
