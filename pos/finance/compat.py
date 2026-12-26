"""Stand-ins for the simplesales apps the POS does not bring (dealer centers, SMS, sales packets).
Accounts only: these features are off."""


def fn_get_center_employee(p_center_code):
    """simplesales dealer centers: not used in the POS"""
    return None


def fn_get_packet_balance(p_client_id):
    """simplesales sales packets: not used in the POS"""
    return (0, 0)


def fn_send_tran_to_message_que(data):
    """simplesales transaction SMS: not brought (no SMS gateway)"""
    return True


# simplesales sms/smstemplate.py (the SMS template a transaction type may send; no SMS in the POS)
TEMPLATE_LIST = (
    ('', '----------------'),
    ('1', 'Sales Invoice'),
    ('2', 'Purchase Bill Payment'),
    ('3', 'Customer Admission'),
    ('4', 'Sales Bill Receive'),
    ('5', 'Customer Balance Advance'),
    ('6', 'Customer Balance Due'),
    ('7', 'Out Customer Invoice'),
    ('8', 'Out Customer Bill'),
)
