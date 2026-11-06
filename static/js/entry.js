// 进货录入：付款方式选"未付款"时清空并禁用付款日期；改成已付款且日期为空时默认填今天
document.addEventListener("DOMContentLoaded", () => {
  const method = document.getElementById("id_pay_method");
  const payDate = document.getElementById("id_pay_date");
  if (!method || !payDate) return;

  function sync(fillToday) {
    const unpaid = method.value === method.dataset.unpaid;
    payDate.disabled = unpaid;
    if (unpaid) {
      payDate.value = "";
    } else if (fillToday && !payDate.value) {
      payDate.value = payDate.dataset.today;
    }
  }

  method.addEventListener("change", () => sync(true));
  sync(false);
});
