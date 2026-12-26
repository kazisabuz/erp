"use strict";

function _classCallCheck(instance, Constructor) { if (!(instance instanceof Constructor)) { throw new TypeError("Cannot call a class as a function"); } }

function _defineProperties(target, props) { for (var i = 0; i < props.length; i++) { var descriptor = props[i]; descriptor.enumerable = descriptor.enumerable || false; descriptor.configurable = true; if ("value" in descriptor) descriptor.writable = true; Object.defineProperty(target, descriptor.key, descriptor); } }

function _createClass(Constructor, protoProps, staticProps) { if (protoProps) _defineProperties(Constructor.prototype, protoProps); if (staticProps) _defineProperties(Constructor, staticProps); return Constructor; }

var table_data
var edit_stock_id

var fn_data_table =
  function () {
    function fn_data_table() {
      _classCallCheck(this, fn_data_table);

      this.init();
    }

    _createClass(fn_data_table, [{
      key: "init",
      value: function init() {
        this.table = this.table();
      }
    }, {
      key: "table",
      value: function table() {
        var branch_code = document.getElementById('id_branch_code').value;
        var app_user_id = document.getElementById('id_app_user_id').value;

        var search_url = "/finance-transaction-authlist-api";
        table_data = $('#dt-table-list').DataTable({
          "processing": true,
          destroy: true,
          "ajax": {
            "url": search_url,
            "type": "GET",
            "dataSrc": "data",
            "data": {
              'app_user_id': app_user_id, 'branch_code': branch_code,
            }
          },
          responsive: true,
          dom: "<'row'<'col-sm-12 col-md-6'l><'col-sm-12 col-md-6'f>>\n        <'table-responsive'tr>\n        <'row align-items-center'<'col-sm-12 col-md-5'i><'col-sm-12 col-md-7 d-flex justify-content-end'p>>",
          language: {
            paginate: {
              previous: '<i class="fa fa-lg fa-angle-left"></i>',
              next: '<i class="fa fa-lg fa-angle-right"></i>'
            }
          },
          columns: [
            { data: 'branch_code' },
            { data: 'tran_type_name' },
            { data: 'transaction_date' },
            { data: 'account_title' },
            { data: 'gl_name' },
            { data: 'tran_amount' },
            { data: 'transaction_narration' },
            { data: 'app_user_id' },
            { data: 'app_data_time' },
            {
              "data": null,
              "defaultContent": '<button type="button" class="btn btn-info btn-sm">Approve</button>' + '&nbsp;&nbsp' +
                '<button type="button" class="btn btn-danger btn-sm">Reject</button>'
            }
          ]
        });
      }
    }]);

    return fn_data_table;
  }();

$(function () {
  $('#btnSearch').click(function () {
    var branch_code = document.getElementById('id_branch_code').value;

    if (branch_code === "") {
      alert("Please Select Branch Name!")
    } else {
      new fn_data_table();
    }
  });
})


$(document).ready(function () {
  $('#id_app_user_id').select2();
  refresh_branch_list('');
  var branch_code = document.getElementById('id_global_branch_code').value;
  refresh_appuser_list(branch_code);
});

$("#id_branch_code").on("change", function () {
  var branch_code = document.getElementById('id_branch_code').value;
  refresh_appuser_list(branch_code);
});

$(window).on('load', function () {
  var global_branch_code = document.getElementById('id_global_branch_code').value;
  $('#id_branch_code').val(global_branch_code);
});

function refresh_branch_list(branch_code) {
  var url = 'finance-choice-branchlist';
  $.ajax({
    url: url,
    data: {
      'branch_code': branch_code
    },
    success: function (data) {
      $("#id_branch_code").html(data);
    }
  });
  return false;
}

$(function () {
  var id = 0
  $('#dt-table-list').on('click', 'button', function () {

    try {
      var table_row = table_data.row(this).data();
      id = table_row['id']
    }
    catch (e) {
      var table_row = table_data.row($(this).parents('tr')).data();
      id = table_row['id']
    }

    var class_name = $(this).attr('class');

    if (class_name == 'btn btn-info btn-sm') {
      fn_transaction_approve(id);
    }

    if (class_name == 'btn btn-danger btn-sm') {
      fn_transaction_reject(id);
    }

  })

  function fn_transaction_approve(id) {
    $("#page_loading").modal("show");
    $.ajax({
      url: "/finance-transaction-approve/" + id,
      type: "POST",
      success: function (data) {
        if (data.form_is_valid) {
          $("#page_loading").modal("hide");
          alert(data.message);
          table_data.ajax.reload();
          if (data.voucher_print) {
            fn_finance_voucher_print(data.branch_code, data.batch_number, data.tran_date);
          }
        } else {
          $("#page_loading").modal("hide");
          alert(data.error_message);
          table_data.ajax.reload();
        }
      },
    });
  }

  function fn_finance_voucher_print(p_branch_code, p_batch_number, p_tran_date) {
    var data_url = 'appauth-report-submit/';
    var report_name = 'finance_voucher_print';
    var report_data = { 'p_branch_code': p_branch_code, 'p_batch_number': p_batch_number, 'p_tran_date': p_tran_date, };
    report_data = JSON.stringify(report_data);
    console.log(report_data)
    $.ajax({
      url: data_url,
      data: {
        'report_name': report_name,
        "report_data": report_data
      },
      cache: "false",
      type: 'POST',
      dataType: 'json',
      success: function (data) {
        if (data.form_is_valid) {
          window.open(data.report_urls + '/finance-report-voucher-print-view', "_blank");
        }
        else {
          alert(data.error_message)
        }
      }
    })
    return false;
  }

  function fn_transaction_reject(id) {
    confirm("Are you sure you want to reject this transaction?").then((e) => {
      if (e == true) {
        $("#page_loading").modal("show");
        $.ajax({
          url: "/finance-transaction-reject/" + id,
          type: "POST",
          success: function (data) {
            if (data.form_is_valid) {
              $("#page_loading").modal("hide");
              alert(data.success_message);
              table_data.ajax.reload();
            } else {
              $("#page_loading").modal("hide");
              alert(data.error_message);
              table_data.ajax.reload();
            }
          },
        });
      }
    });

  }


})