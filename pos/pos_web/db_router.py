"""The 'erp' app's models are tables of the spinning mills ERP: read from the "erp" connection, never written,
never migrated. Everything else is in the POS database."""

ERP_APP = "erp"


class ErpRouter:
    def db_for_read(self, model, **hints):
        return "erp" if model._meta.app_label == ERP_APP else None

    def db_for_write(self, model, **hints):
        if model._meta.app_label == ERP_APP:
            raise PermissionError("ERP tables are read-only in the POS (change them in the ERP).")
        return None

    def allow_relation(self, obj1, obj2, **hints):
        a, b = obj1._meta.app_label == ERP_APP, obj2._meta.app_label == ERP_APP
        return True if a == b else None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if app_label == ERP_APP:
            return False                     # ERP tables belong to the ERP project
        return db == "default"
