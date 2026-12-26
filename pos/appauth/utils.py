"""appauth helpers the accounts (finance) app uses (trimmed from simplesales appauth/utils.py)."""
import datetime
import logging

from django.db import connection

from appauth.models import *  # noqa: F401,F403
from appauth.validations import *  # noqa: F401,F403

logger = logging.getLogger(__name__)

HEAD_OFFICE = 100          # the one branch of the POS


def fn_get_reports_parameter(p_app_user_id):
    data = dict()
    parm_list = Report_Parameter.objects.filter(app_user_id=p_app_user_id)
    for param in parm_list:
        try:
            if param.parameter_name in ('p_from_date','p_upto_date','p_ason_date'):
                date_object = datetime.datetime.strptime(param.parameter_values, '%Y-%m-%d')
                # print(date_object,'strptime')//parse time 
                parameter_values = date_object.strftime("%d-%m-%Y")
                # print(parameter_values,'strftime')//formating time 
            else:
                parameter_values = param.parameter_values
        except Exception as e:
            parameter_values = param.parameter_values
        data[param.parameter_name]=parameter_values
    return data


def fn_get_query_result(sql):
    with connection.cursor() as cursor:
        cursor.execute(sql)
        columns = [column[0] for column in cursor.description]
        results = []
        for row in cursor.fetchall():
            results.append(dict(zip(columns, row)))
    return results


def get_inv_number(p_inv_code, p_branch_code, p_inv_prefix, p_inv_naration, p_length):
    cursor = connection.cursor()
    cursor.callproc("fn_get_inventory_number", [
                    p_inv_code, p_branch_code, p_inv_prefix, p_inv_naration, p_length])
    inv_number = cursor.fetchone()
    return inv_number


def get_business_date(p_branch_code, p_app_user=None):
    cbd = datetime.date.today()
    #glob_param = Global_Parameters.objects.get()
    #cbd = glob_param.current_business_day
    return cbd


def fn_get_top_due_customer(p_branch_code=0, p_total_due=0):
    return []          # simplesales dashboard: not in the POS


def fn_get_top_due_supplier(p_branch_code=0, p_total_due=0):
    return []


def fn_get_top_profit_product(p_branch_code=0):
    return []


def fn_get_low_profit_product(p_branch_code=0):
    return []
