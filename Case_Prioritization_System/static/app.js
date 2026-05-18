// Multi-page UI enhancements (AJAX results injection DISABLED for true page navigation)
// Search/filter, modals, toggles preserved

document.addEventListener('DOMContentLoaded', function() {
  const search = document.getElementById('case-search');
  if (search) {
    search.addEventListener('input', function() {
      const q = this.value.toLowerCase().trim();
      const cards = document.querySelectorAll('.case-card');
      cards.forEach(card => {
        const txt = card.innerText.toLowerCase();
        card.style.display = q === '' || txt.includes(q) ? '' : 'none';
      });
    });
  }

  const clearBtn = document.getElementById('clear-uploads');
  if (clearBtn) {
    clearBtn.addEventListener('click', function(e) {
      e.preventDefault();
      if (confirm('Clear all uploaded files? This cannot be undone.')) {
        const form = document.getElementById('clear-form');
        if (form) form.submit();
      }
    });
  }

  // toggle recent uploads list (used in dashboard)
  const toggle = document.getElementById('toggle-uploads');
  const uploadsList = document.getElementById('uploads-list');
  if (toggle && uploadsList) {
    toggle.addEventListener('click', function() {
      const isHidden = uploadsList.style.display === 'none' || uploadsList.style.display === '';
      uploadsList.style.display = isHidden ? 'block' : 'none';
      toggle.innerText = isHidden ? 'Hide recent files' : 'Show recent files';
    });
  }

  // dismiss recent uploads notice (kept for upload flow)
  const dismissBtn = document.getElementById('dismiss-upload-note');
  if (dismissBtn) {
    dismissBtn.addEventListener('click', function() {
      fetch('/clear_recent_uploads', {method:'POST', credentials:'same-origin'})
        .then(() => { dismissBtn.closest('div').remove(); })
        .catch(() => { alert('Could not dismiss'); });
    });
  }

  // File details modal (for dashboard uploads list)
  const modal = document.getElementById('file-modal');
  const modalBody = document.getElementById('modal-body');
  const modalClose = document.getElementById('modal-close');
  if (modalClose) {
    modalClose.addEventListener('click', function() {
      modal.style.display = 'none';
      modalBody.innerHTML = '';
    });
  }

  // Bind file buttons (no cloning needed since no AJAX injection)
  function bindFileButtons() {
    document.querySelectorAll('.file-btn').forEach(btn => {
      btn.addEventListener('click', function() {
        const fname = this.dataset.fname;
        if (!fname) return;
        fetch(`/file_info?filename=${encodeURIComponent(fname)}`)
          .then(r => r.json())
          .then(data => {
            modalBody.innerHTML = 
              `<h3>${data.filename}</h3>` +
              `<p><strong>Priority:</strong> ${data.priority || 'N/A'}</p>` +
              `<p><strong>Category:</strong> ${data.category || 'N/A'}</p>` +
              `<pre style="white-space:pre-wrap;max-height:360px;overflow:auto">${data.text || ''}</pre>`;
            modal.style.display = 'block';
          }).catch(err => alert('Could not fetch file details'));
      });
    });
  }
  bindFileButtons();

  // REMOVED: Manual priority generation form handlers (form removed from index.html)
  // REMOVED: AJAX process injection (processLinks handler) - now uses full page navigation
  // REMOVED: Chart loading (canvas removed from index.html)
});

