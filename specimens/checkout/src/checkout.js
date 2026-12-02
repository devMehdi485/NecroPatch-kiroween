function submitOrder() {
    $.post("/api/order", { order: $("#order").val() });
    $("#status").text("Submitted");
}
$("#panel").on("click", "#send", submitOrder);
$("#order").bind("change", function () {
    $("#status").text("Ready");
});
