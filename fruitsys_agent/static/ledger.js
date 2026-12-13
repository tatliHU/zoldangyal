const form = document.querySelector('form');
const submit = form.querySelector('[type=submit]');
const loading = document.querySelector('#loading');
const problem = document.querySelector('#problem');
const inputs = [...form.querySelectorAll('input[type=file]')];

for (const input of inputs) {
  const box = input.closest('.photo');
  const preview = box.querySelector('img');
  const status = box.querySelector('span');
  const camera = box.querySelector('.camera');
  const upload = box.querySelector('.upload');
  // Both actions use the same file field so only the latest choice is submitted.
  camera.onclick = () => {
    input.accept = 'image/*';
    input.setAttribute('capture', 'environment');
    input.click();
  };
  upload.onclick = () => {
    input.removeAttribute('capture');
    input.accept = 'image/jpeg,image/png,image/webp';
    input.click();
  };
  function updatePreview() {
    const file = input.files[0];
    if (preview.src) URL.revokeObjectURL(preview.src);
    preview.hidden = !file;
    preview.removeAttribute('src');
    if (file) preview.src = URL.createObjectURL(file);
    status.textContent = file?.name || 'JPEG, PNG vagy WebP';
    camera.textContent = file ? 'Új fotó' : 'Fotózás';
    problem.hidden = true;
  }
  input.onchange = updatePreview;
  input.oninvalid = event => {
    event.preventDefault();
    if (input === inputs.find(field => !field.files.length)) {
      problem.textContent = inputs.indexOf(input) === 0 ? 'Add hozzá az első fotót.' : 'Add hozzá a második fotót.';
      problem.hidden = false;
      camera.focus();
    }
  };
  input.hidden = true;
  box.querySelector('.choices').style.display = 'flex';
  window.addEventListener('pageshow', updatePreview);
}

form.onsubmit = event => {
  if (loading.open) return event.preventDefault();
  if (inputs.reduce((sum, field) => sum + field.files[0].size, 0) >= 25 * 1024 ** 2) {
    event.preventDefault();
    problem.textContent = 'Válassz kisebb fotókat. A két kép együttes mérete legyen kisebb 25 MB-nál.';
    problem.hidden = false;
    return;
  }
  submit.disabled = true;
  loading.showModal();
};
loading.oncancel = event => event.preventDefault();
window.addEventListener('pageshow', () => {
  loading.close();
  submit.disabled = false;
});
document.querySelector('#results')?.scrollIntoView();

const threshold = document.querySelector('#threshold');
if (threshold) {
  const table = document.querySelector('#ledger');
  function filterRows() {
    const active = threshold.getAttribute('aria-checked') === 'true';
    let count = 0, review = 0, heading;
    for (const row of table.tBodies[0].rows) {
      if (row.hasAttribute('data-sheet')) {
        heading = row;
        heading.hidden = true;
        continue;
      }
      row.hidden = active && row.hasAttribute('data-small');
      if (row.hidden) continue;
      if (heading) heading.hidden = false;
      count++;
      if (row.hasAttribute('data-review')) review++;
    }
    table.hidden = count === 0;
    document.querySelector('#no-matches').hidden = count !== 0;
    document.querySelector('#row-count').textContent = count + ' tétel · ' + review + ' ellenőrizendő';
  }
  threshold.hidden = false;
  threshold.onclick = () => {
    threshold.setAttribute('aria-checked', threshold.getAttribute('aria-checked') !== 'true');
    filterRows();
  };
  filterRows();
}
