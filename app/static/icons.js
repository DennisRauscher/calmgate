/*
 * CalmGate Core Icons
 * Minimal geometric 24x24 grid, uniform 1.75px stroke, rounded caps & joins.
 */
(function () {
  const PATHS = {
    queue:
      '<rect x="3.5" y="4.5" width="17" height="5.5" rx="2"/><rect x="3.5" y="13.5" width="17" height="6" rx="2"/><path d="M8 7.25h4M8 16.5h6"/>',
    ledger:
      '<path d="M12 3.25l7 2.8v5.55c0 4.45-2.95 7.75-7 9.15-4.05-1.4-7-4.7-7-9.15V6.05l7-2.8z"/><path d="M9.25 12.1l1.9 1.9 3.7-3.9"/>',
    policy:
      '<path d="M4.5 7h15M4.5 17h15"/><circle cx="9.5" cy="7" r="2.25" fill="currentColor" fill-opacity="0.14"/><circle cx="14.5" cy="17" r="2.25" fill="currentColor" fill-opacity="0.14"/>',
    demo:
      '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M10 9.25l5 2.75-5 2.75v-5.5z" fill="currentColor" fill-opacity="0.16"/>',
    check:
      '<path d="M5.5 12.75l4.25 4.25L18.75 7.5"/>',
    close:
      '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
    bolt:
      '<path d="M13 3.5L6.5 13h5l-1 7.5L17.5 11h-5l.5-7.5z" fill="currentColor" fill-opacity="0.14"/>',
    edit:
      '<path d="M4.5 19.5h4.25L18.5 9.75a2.12 2.12 0 0 0-3-3L5.75 16.5v3z"/><path d="M13.75 8.5l3 3"/>',
    lock:
      '<rect x="5.5" y="10.5" width="13" height="9.5" rx="2" fill="currentColor" fill-opacity="0.1"/><path d="M8.5 10.5V7.75a3.5 3.5 0 0 1 7 0v2.75"/>',
    unlock:
      '<rect x="5.5" y="10.5" width="13" height="9.5" rx="2" fill="currentColor" fill-opacity="0.12"/><path d="M8.5 10.5V7.75a3.5 3.5 0 0 1 6.6-1.6"/>',
    phone:
      '<rect x="6.5" y="3" width="11" height="18" rx="2.5"/><path d="M10.5 17.5h3"/>',
    external:
      '<path d="M14.5 5.5h4v4M18.5 5.5l-8.5 8.5"/><path d="M11 6.5H6.5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h9a2 2 0 0 0 2-2V13"/>',
    shield:
      '<path d="M12 3.25l7 2.8v5.55c0 4.45-2.95 7.75-7 9.15-4.05-1.4-7-4.7-7-9.15V6.05l7-2.8z" fill="currentColor" fill-opacity="0.12"/>',
    alert:
      '<path d="M12 4l8.2 14.5a1.2 1.2 0 0 1-1.04 1.8H4.84a1.2 1.2 0 0 1-1.04-1.8L12 4z" fill="currentColor" fill-opacity="0.12"/><path d="M12 9.5v4.25M12 16.75h.01"/>',
    plus:
      '<path d="M12 5.5v13M5.5 12h13"/>',
    download:
      '<path d="M12 4.5v10.5M8 11.5l4 4 4-4"/><path d="M5 19h14"/>',
    refresh:
      '<path d="M18.5 12a6.5 6.5 0 1 1-1.9-4.6L19 9.5"/><path d="M19 5.5v4h-4"/>',
    layers:
      '<path d="M12 4L4 8.5 12 13l8-4.5L12 4z" fill="currentColor" fill-opacity="0.14"/><path d="M4 12.5L12 17l8-4.5M4 16.5L12 21l8-4.5"/>',
    eye:
      '<path d="M3.5 12s3.2-5.5 8.5-5.5S20.5 12 20.5 12s-3.2 5.5-8.5 5.5S3.5 12 3.5 12z"/><circle cx="12" cy="12" r="2.25" fill="currentColor" fill-opacity="0.16"/>'
  };

  window.hgIcon = function (name, cls = 'w-4 h-4') {
    const body = PATHS[name] || '';
    return `<svg class="${cls} shrink-0 inline-block" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
  };
})();
