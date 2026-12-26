from django.shortcuts import render
from django.views.generic import TemplateView, ListView
from rest_framework import generics
from django.db.models import Case, CharField, Value, When, F
from rest_framework.generics import ListAPIView
# Create your views here.

from appauth.models import *
from rest_framework.pagination import PageNumberPagination,LimitOffsetPagination
from django.db.models import Case, CharField, Value, When, F, Q
from apifinance.serializers import *
from sales.models import Clients
from finance.utils import fn_get_transaction_account_type, fn_get_transaction_account_type_screen
class finance_transaction_listpagination(LimitOffsetPagination):
    page_query_param='offset'
    page_size_query_param='limit'

class finance_ledger_pagination(LimitOffsetPagination):
    page_query_param='offset'
    page_size_query_param='limit'



class tran_type_pagination(LimitOffsetPagination):
    page_query_param = "offset" 
    page_size_query_param="limit"
  
class General_Ledger_ApiView(generics.ListAPIView):
    pagination_class=finance_ledger_pagination
    serializer_class = General_Ledger_Serializer

    def get_queryset(self):
        gl_code = self.request.query_params.get('gl_code', None)
        gl_name = self.request.query_params.get('gl_name', None)
        search = self.request.query_params.get('search', None)

        queryset = General_Ledger.objects.filter().order_by('gl_name')

        if gl_code:
            queryset = queryset.filter(gl_code=gl_code)

        if search:
            queryset=queryset.filter(Q(gl_name__icontains=search) | Q(gl_code__icontains=search))
        if gl_name:
            queryset = queryset.filter(client_name__icontains=gl_name)
        return queryset


class Transaction_Type_ApiView(generics.ListAPIView):
    pagination_class=tran_type_pagination
    serializer_class = Transaction_Type_Serializer

    def get_queryset(self):
        search = self.request.query_params.get('search', None)
        print(search)
        tran_type_name = self.request.query_params.get('tran_type_name', None)
        transaction_screen = self.request.query_params.get('transaction_screen', None)
        queryset = Transaction_Type.objects.filter().order_by('tran_type_name')

        if tran_type_name:
            queryset = queryset.filter(tran_type_name=tran_type_name)

        if transaction_screen:
            queryset = queryset.filter(transaction_screen=transaction_screen)
        if search:
            queryset = queryset.filter(Q(tran_type_name__icontains=search) | Q(transaction_screen=search))

        return queryset


class Ledger_Transaction_Type_ApiView(generics.ListAPIView):
    serializer_class = Ledger_Transaction_Type_Serializer

    def get_queryset(self):
        tran_type_id = self.request.query_params.get('tran_type_id', None)
        queryset = Ledger_Transaction_Type.objects.filter().order_by('tran_type_id')
        if tran_type_id:
            queryset = queryset.filter(tran_type_id=tran_type_id)

        return queryset


class Cash_And_Bank_Ledger_ApiView(generics.ListAPIView):
    serializer_class = Cash_And_Bank_Ledger_Serializer

    def get_queryset(self):

        queryset = Cash_And_Bank_Ledger.objects.filter().order_by('branch_code', 'gl_code')

        return queryset


class Account_Type_ApiView(generics.ListAPIView):
    serializer_class = Account_Type_Serializer

    def get_queryset(self):

        queryset = Account_Type.objects.filter().order_by('account_type_code')

        return queryset


class Client_Type_ApiView(generics.ListAPIView):
    serializer_class = Client_Type_Serializer

    def get_queryset(self):

        queryset = Client_Type.objects.filter().order_by('client_type_name')

        return queryset


class Client_Account_Mapping_ApiView(generics.ListAPIView):
    serializer_class = Client_Account_Mapping_Serializer

    def get_queryset(self):
        queryset = Client_Account_Mapping.objects.filter().order_by('client_type_code')
        return queryset

class Transaction_Table_ApiView(generics.ListAPIView):
    serializer_class = Transaction_Table_Serializer

    def get_queryset(self):
        branch_code = self.request.session.get('branch_code')
        app_user_id = self.request.session.get('app_user_id')
        queryset = Transaction_Table.objects.filter(
            app_user_id=app_user_id).order_by('-app_data_time')

        return queryset

class Transaction_Master_ApiView(generics.ListAPIView):
    serializer_class = Transaction_Master_Serializer

    def get_queryset(self):
        tran_from_date = self.request.query_params.get('tran_from_date', None)
        tran_upto_date = self.request.query_params.get('tran_upto_date', None)
        branch_code = self.request.query_params.get('branch_code', None)
        center_code = self.request.query_params.get('center_code', None)
        app_user_id = self.request.query_params.get('app_user_id', None)
        accounts_transaction = self.request.query_params.get('accounts_transaction', None)
        from_batch_number = self.request.query_params.get(
            'from_batch_number', None)
        upto_batch_number = self.request.query_params.get(
            'upto_batch_number', None)

        if tran_from_date == tran_upto_date:
            tran_date = tran_from_date
        else:
            tran_date = None

        queryset = Transaction_Master.objects.filter().order_by('-app_data_time')

        if tran_date:
            queryset = queryset.filter(transaction_date=tran_date)

        if app_user_id:
            queryset = queryset.filter(app_user_id=app_user_id)

        if branch_code:
            queryset = queryset.filter(branch_code=branch_code)

        if center_code:
            queryset = queryset.filter(center_code=center_code)

        if from_batch_number:
            queryset = queryset.filter(batch_number__gte=from_batch_number)

        if upto_batch_number:
            queryset = queryset.filter(batch_number__lte=upto_batch_number)

        if tran_from_date and tran_upto_date:
            queryset = queryset.filter(
                transaction_date__gte=tran_from_date, transaction_date__lte=tran_upto_date)
        
        if accounts_transaction:
            queryset = queryset.filter(tran_source_table__in=["JOURNAL_POST","CASH"])

        return queryset

class Finance_Query_Table_ApiView(generics.ListAPIView):
    serializer_class = Finance_Query_Table_Serializer

    def get_queryset(self):
        app_user_id = self.request.session.get('app_user_id')
        queryset = Query_Table.objects.filter(app_user_id=app_user_id)

        return queryset


class Search_Accounts_ApiView(generics.ListAPIView):
    serializer_class = Search_Accounts_Serializer

    def get_queryset(self):
        input_text = self.request.query_params.get('q', None)
        account_type = self.request.query_params.get('account_type', None)
        tran_screen = self.request.query_params.get('tran_screen', None)
        transaction_type = self.request.query_params.get('transaction_type', None)

        if transaction_type and tran_screen:
            account_type, client_type =  (
                tran_screen, transaction_type)

        if not transaction_type and not account_type and tran_screen:
            account_type, client_type = fn_get_transaction_account_type(
                tran_screen)

        # if input_text:
        #     queryset = Accounts_Balance.objects.filter(client_id=input_text, account_type=account_type,
        #                                                account_closing_date__isnull=True).order_by('account_title')
        ignore_clients=Clients.objects.filter(client_name__icontains=input_text,client_status='I').values('client_id')
        
        ignore_clients_id=[]
        for client in ignore_clients:
            if client['client_id'] not in ignore_clients_id:
                ignore_clients_id.append(client['client_id'])
        
        if input_text:
            queryset = Accounts_Balance.objects.filter(account_title__icontains=input_text, account_type=account_type,
                                                       account_closing_date__isnull=True).exclude(client_id__in=ignore_clients_id).order_by('account_title')
        return queryset


class Search_Accounts_Name_ApiView(generics.ListAPIView):
    serializer_class = Search_Accounts_Serializer

    def get_queryset(self):
        input_text = self.request.query_params.get('q', None)
        account_type = self.request.query_params.get('account_type', None)
        tran_screen = self.request.query_params.get('tran_screen', None)
        transaction_type = self.request.query_params.get(
            'transaction_type', None)

        if transaction_type and tran_screen:
            account_type, client_type = fn_get_transaction_account_type_screen(
                tran_screen, transaction_type)

        if not transaction_type and not account_type and tran_screen:
            account_type, client_type = fn_get_transaction_account_type(
                tran_screen)
        ignore_clients=Clients.objects.filter(client_name__icontains=input_text,client_status='I').values('client_id')
        
        ignore_clients_id=[]
        for client in ignore_clients:
            if client['client_id'] not in ignore_clients_id:
                ignore_clients_id.append(client['client_id'])
        if input_text:
            queryset = Accounts_Balance.objects.filter(account_title__icontains=input_text, account_type=account_type,
                                                       account_closing_date__isnull=True).exclude(client_id__in=ignore_clients_id).order_by('account_title')
        return queryset


class Accounts_Balance_ApiView(generics.ListAPIView):
    serializer_class = Accounts_Balance_Serializer

    def get_queryset(self):
        client_id = self.request.query_params.get('client_id', None)
        phone_number = self.request.query_params.get('phone_number', None)
        account_number = self.request.query_params.get('account_number', None)
        branch_code = self.request.query_params.get('branch_code', None)
        account_type = self.request.query_params.get('products_type', None)
        queryset = Accounts_Balance.objects.filter().order_by('account_title')

        if client_id:
            queryset = queryset.filter(client_id=client_id)

        if phone_number:
            queryset = queryset.filter(phone_number=phone_number)

        if account_number:
            queryset = queryset.filter(account_number=account_number)

        if account_type:
            queryset = queryset.filter(account_type=account_type)

        if branch_code:
            queryset = queryset.filter(branch_code=branch_code)

        return queryset


class Tran_Telbal_Details_ApiView(generics.ListAPIView):
    serializer_class = Tran_Telbal_Details_Serializer

    def get_queryset(self):
        org_teller_id = self.request.query_params.get('org_teller_id', None)
        transaction_date = self.request.query_params.get(
            'transaction_date', None)
        branch_code = self.request.query_params.get('branch_code', None)
        auth_pending = self.request.query_params.get('auth_pending', None)

        queryset = Tran_Telbal_Details.objects.filter(
            org_teller_id=org_teller_id).order_by('transaction_date')

        if transaction_date:
            queryset = queryset.filter(transaction_date=transaction_date)

        if branch_code:
            queryset = queryset.filter(branch_code=branch_code)

        if auth_pending == 'Y':
            queryset = queryset.filter(auth_by__isnull=True)

        return queryset


class Deposit_Receive_ApiView(generics.ListAPIView):
    serializer_class = Deposit_Receive_Serializer

    def get_queryset(self):
        account_number = self.request.query_params.get('account_number', None)
        branch_code = self.request.query_params.get('branch_code', None)
        from_date = self.request.query_params.get('from_date', None)
        upto_date = self.request.query_params.get('upto_date', None)

        if from_date == upto_date:
            deposit_date = upto_date
            from_date = None
            upto_date = None

        queryset = Deposit_Receive.objects.filter().order_by('-deposit_date')

        if account_number:
            queryset = queryset.filter(account_number=account_number)

        if branch_code:
            queryset = queryset.filter(branch_code=branch_code)

        if deposit_date:
            queryset = queryset.filter(deposit_date=deposit_date)

        if from_date:
            queryset = queryset.filter(deposit_date__gte=from_date)

        if upto_date:
            queryset = queryset.filter(deposit_date__lte=upto_date)

        return queryset


class Deposit_Payment_ApiView(generics.ListAPIView):
    serializer_class = Deposit_Payment_Serializer

    def get_queryset(self):
        account_number = self.request.query_params.get('account_number', None)
        branch_code = self.request.query_params.get('branch_code', None)
        from_date = self.request.query_params.get('from_date', None)
        upto_date = self.request.query_params.get('upto_date', None)

        if from_date == upto_date:
            payment_date = upto_date
            from_date = None
            upto_date = None

        queryset = Deposit_Payment.objects.filter().order_by('-payment_date')

        if account_number:
            queryset = queryset.filter(account_number=account_number)

        if branch_code:
            queryset = queryset.filter(branch_code=branch_code)

        if payment_date:
            queryset = queryset.filter(payment_date=payment_date)

        if from_date:
            queryset = queryset.filter(payment_date__gte=from_date)

        if upto_date:
            queryset = queryset.filter(payment_date__lte=upto_date)

        return queryset


class Charges_ApiView(generics.ListAPIView):
    serializer_class = Charges_Serializer

    def get_queryset(self):
        charges_code = self.request.query_params.get('charges_code')
        actype_code = self.request.query_params.get('actype_code')

        queryset = Charges.objects.filter().order_by('charges_name')

        if charges_code:
            queryset = queryset.filter(charges_code=charges_code)

        if actype_code:
            queryset = queryset.filter(actype_code=actype_code)

        return queryset


class IBR_Transaction_Api_View(generics.ListAPIView):
    serializer_class = IBR_Transaction_Serializer
    def get_queryset(self):
        app_user_id = self.request.session.get('app_user_id')
        branch_code = self.request.query_params.get('branch_code',None)
        tran_status = self.request.query_params.get('tran_status',None)
        from_date = self.request.query_params.get('from_date',None)
        upto_date = self.request.query_params.get('upto_date',None)

        queryset = Transaction_Ibr.objects.filter().order_by('transaction_date')

        if branch_code:
            queryset = queryset.filter(res_branch_code=branch_code)

        if from_date==upto_date:
            queryset = queryset.filter(transaction_date=from_date)
        else:
            if from_date:
                queryset = queryset.filter(transaction_date__gte=from_date)

            if upto_date:
                queryset = queryset.filter(transaction_date__lte=upto_date)

        if tran_status:
            queryset = queryset.filter(tran_status=tran_status)

        return queryset


class Transaction_Table_Ledger_ApiView(generics.ListAPIView):
    serializer_class = Transaction_Table_Ledger_Serializer

    def get_queryset(self):
        app_user_id = self.request.session.get('app_user_id')
        queryset = Transaction_Table_Ledger.objects.filter(app_user_id=app_user_id)

        return queryset
