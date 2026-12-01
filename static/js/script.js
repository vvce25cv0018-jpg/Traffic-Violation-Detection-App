document.addEventListener('DOMContentLoaded', () => {
  const clock = document.querySelector('[data-live-clock]');
  if (clock) {
    const update = () => { clock.textContent = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }); };
    update();
    window.setInterval(update, 1000);
  }

  document.querySelectorAll('[data-filter]').forEach((input) => {
    input.addEventListener('input', () => {
      const query = input.value.toLowerCase();
      document.querySelectorAll('[data-row]').forEach((row) => {
        row.hidden = query && !row.textContent.toLowerCase().includes(query);
      });
    });
  });

  const livePage = document.querySelector('[data-live-page]')?.dataset.livePage;
  if (['dashboard', 'monitoring', 'toll'].includes(livePage)) {
    window.setTimeout(() => window.location.reload(), 10000);
  }
});
