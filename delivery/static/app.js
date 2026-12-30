/* Copy text to clipboard */
function copyText(text, btn) {
  navigator.clipboard.writeText(text).then(() => {
    const orig = btn.textContent;
    btn.textContent = 'Copied!';
    setTimeout(() => { btn.textContent = orig; }, 1500);
  });
}

/* Toggle inline edit mode on a draft card */
function toggleEdit(cardId) {
  const body     = document.getElementById(cardId + '-body');
  const textarea = document.getElementById(cardId + '-textarea');
  const editing  = textarea.classList.contains('visible');

  if (editing) {
    textarea.classList.remove('visible');
    body.classList.remove('hidden');
  } else {
    textarea.classList.add('visible');
    body.classList.add('hidden');
    // keep approve/edit-save hidden input in sync as user types
    textarea.addEventListener('input', () => {
      const approveInput = document.getElementById(cardId + '-approve-content');
      const editInput    = document.getElementById(cardId + '-edit-content');
      if (approveInput) approveInput.value = textarea.value;
      if (editInput)    editInput.value    = textarea.value;
    });
    // show save button for approved cards
    const editForm = document.getElementById(cardId + '-edit-form');
    if (editForm) editForm.style.display = 'inline';
  }
}

/* Expand full draft text */
function toggleReadMore(cardId, fullText) {
  const body = document.getElementById(cardId + '-body');
  const textarea = document.getElementById(cardId + '-textarea');
  body.textContent = fullText;
  textarea.value   = fullText;
  event.target.style.display = 'none';
}

/* Type toggle on polish page */
function setType(type) {
  document.getElementById('draft-type-input').value = type;
  document.querySelectorAll('.type-toggle-btn').forEach(btn => {
    btn.classList.toggle('active', btn.textContent.toLowerCase() === type);
  });
}
