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

// Leave room for multipart headers under a 1 MiB proxy limit.
const photoBudget = 450 * 1024;

async function preparePhoto(file) {
  if (file.size <= photoBudget) return file;
  const image = new Image();
  const canvas = document.createElement('canvas');
  image.src = URL.createObjectURL(file);
  try {
    await image.decode();
    const longest = Math.max(image.naturalWidth, image.naturalHeight);
    for (let edge = Math.min(3000, longest); edge >= 1; edge = Math.floor(edge * 0.8)) {
      canvas.width = Math.max(1, Math.round(image.naturalWidth * edge / longest));
      canvas.height = Math.max(1, Math.round(image.naturalHeight * edge / longest));
      const context = canvas.getContext('2d');
      context.fillStyle = 'white';
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      for (const quality of [0.9, 0.82, 0.76]) {
        const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', quality));
        if (!blob) throw new Error('JPEG encoding failed');
        if (blob.size <= photoBudget) return new File([blob], 'photo.jpg', {type: blob.type});
      }
    }
    throw new Error('Photo too large');
  } finally {
    URL.revokeObjectURL(image.src);
    canvas.width = canvas.height = 0;
  }
}

form.onsubmit = async event => {
  event.preventDefault();
  if (loading.open) return;
  submit.disabled = true;
  loading.showModal();
  try {
    // Process sequentially to limit peak memory on phones.
    const photos = new Map();
    for (const input of inputs) {
      photos.set(input.name, await preparePhoto(input.files[0]));
    }
    form.addEventListener('formdata', event => {
      for (const [name, file] of photos) event.formData.set(name, file);
    }, {once: true});
    form.submit();
  } catch {
    loading.close();
    submit.disabled = false;
    problem.textContent = 'Nem sikerült előkészíteni a fotókat. Próbálj kisebb JPEG-képeket választani.';
    problem.hidden = false;
  }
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
