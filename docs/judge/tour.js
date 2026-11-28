const steps = [...document.querySelectorAll('.step')];
const picker = document.querySelector('#picker');
const previous = document.querySelector('#prev');
const next = document.querySelector('#next');
function selectStep() {
  const index = Math.max(0, steps.findIndex(step => '#' + step.id === location.hash));
  steps.forEach((step, number) => { step.hidden = number !== index; });
  picker.value = steps[index].id;
  previous.disabled = index === 0;
  next.disabled = index === steps.length - 1;
}
function jump(id) { history.pushState(null, '', '#' + id); selectStep(); }
picker.onchange = () => jump(picker.value);
previous.onclick = () => jump(steps[picker.selectedIndex - 1].id);
next.onclick = () => jump(steps[picker.selectedIndex + 1].id);
window.addEventListener('hashchange', selectStep);
window.addEventListener('popstate', selectStep);
selectStep();
document.querySelector('.tour-controls').hidden = false;
