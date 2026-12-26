//Sidebar menu
$(function() {
    var current = location.pathname;
    $('#stacked-menu li a').each(function() {
        var $this = $(this);
        // if the current path is like this link, make it active
        if ($this.attr('href').indexOf(current) !== -1) {
            $this.addClass('has-active active-color');
            // this.parent().addClass('has-active');
            $this.parents('.has-child').addClass('has-open has-active')
        }
    })

})
setTimeout(() => {
    var element = document.getElementById("invoice_barcode");
   
    //If it isn't "undefined" and it isn't "null", then it exists.
    if(typeof(element) != 'undefined' && element != null){
        JsBarcode("#invoice_barcode").init();
    }     
}, 1000);

let myPromise = new Promise(function(myResolve, myReject) {
    // "Producing Code" (May take some time)

    myResolve(); // when successful
    myReject(); // when error
});

// "Consuming Code" (Must wait for a fulfilled Promise)
myPromise.then(
    function(value) { /* code if successful */ },
    function(error) { /* code if some error */ }
);

function print_div_data(divName,pos) {
    var promise = new Promise(function(resolve, reject) {
        var divContents = document.getElementById(divName).innerHTML;
        // var title = document.getElementById('print_title').value;
        var css1 = window.location.origin + "/static/assets/stylesheets/bootstrap5/css/bootstrap.min.css"
        if (pos) {
            var css2 = window.location.origin + "/static/assets/stylesheets/report-page-pos-portrait.css"
        }
        var js1 = window.location.origin + "/static/assets/stylesheets/bootstrap5/js/bootstrap.bundle.js"
        var a = window.open();
        a.document.write('<html><head>');
        // a.document.write('<title>'+title+'</title>');
        a.document.write('<link rel="stylesheet" href="' + css1 + '">');
        if (pos) {
            a.document.write('<link rel="stylesheet" href="' + css2 + '">');
        }
        a.document.write('<script src="'+js1+'"></script>');
        a.document.write('</head><body>');
        a.document.write(divContents);
        a.document.write('</body></html>');
        a.document.close();
        if (a.document) {
            resolve(a)
        } else {
            reject(("It is a failure lode print window."));
        }
    });
    return promise;
}

function print_div(div,pos=true) {
    print_div_data(div,pos).then(x => {
        setTimeout(() => {
            x.print()
        }, 500);
        x.onafterprint = x.close;
    }).catch(err => {
        alert("Error: " + err);
    })
}