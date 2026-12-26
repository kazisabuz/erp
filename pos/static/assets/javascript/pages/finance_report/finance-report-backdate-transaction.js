// Back date transaction report (POS: written new, the simplesales source had no script for this page)
$(function () {
	$('#btnSubmit').click(function () {
		save_and_show_report();
	});
});

function save_and_show_report() {
	var data_url = $("#report_data").attr('data-url');
	var report_data = {
		'p_branch_code': $('#id_branch_code').val(), 'p_from_date': $('#id_from_date').val(),
		'p_upto_date': $('#id_upto_date').val(), 'p_user_id': $('#id_app_user_id').val()
	};
	var report_url = $('#report_url').val();
	$('#page_loading').modal('show');
	$.ajax({
		url: data_url,
		data: { 'report_name': $('#report_name').val(), "report_data": JSON.stringify(report_data) },
		cache: "false",
		type: 'POST',
		dataType: 'json',
		success: function (data) {
			$('#page_loading').modal('hide');
			if (data.form_is_valid) {
				window.open(data.report_urls + "/" + report_url, "_blank");
			} else {
				Swal.fire({ position: 'top-center', icon: 'error', title: data.error_message });
			}
		}
	});
	return false;
}

$(document).ready(function () {
	refresh_branch_list('');
	refresh_user_list($('#id_global_branch_code').val() || '100');
});

function refresh_branch_list(branch_code) {
	$.ajax({ url: '/finance-choice-branchlist', data: { 'branch_code': branch_code },
		success: function (data) { $("#id_branch_code").html(data); $('#id_branch_code').val($('#id_global_branch_code').val()); } });
}

function refresh_user_list(branch_code) {
	$.ajax({ url: '/appauth-choice-appuserlist', data: { 'branch_code': branch_code },
		success: function (data) { $("#id_app_user_id").html(data); } });
}
