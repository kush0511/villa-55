/* Architecture review page: "As drawn / Revised" switches. No dependencies. */
(function () {
  "use strict";
  document.documentElement.classList.add("js");
  var switches = document.querySelectorAll(".rv-switch");
  Array.prototype.forEach.call(switches, function (sw) {
    var cmp = sw.parentNode.querySelector(".rv-cmp");
    if (!cmp) return;
    var buttons = sw.querySelectorAll("button");
    function show(v) {
      cmp.setAttribute("data-show", v);
      Array.prototype.forEach.call(buttons, function (b) {
        b.setAttribute("aria-pressed", b.getAttribute("data-show") === v ? "true" : "false");
      });
    }
    show(cmp.getAttribute("data-show") || "a");
    Array.prototype.forEach.call(buttons, function (b) {
      b.addEventListener("click", function () { show(b.getAttribute("data-show")); });
    });
  });
})();
