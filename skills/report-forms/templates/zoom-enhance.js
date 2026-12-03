/* zoom-enhance.js — экранные улучшения отчётов (только @media screen; PDF не затрагивается).
   Подключается в конце <body>. Требует разметку: <div class="sheet"> вокруг контента. */
(function () {
  var ov = document.createElement('div');
  ov.id = 'zoomov';
  ov.innerHTML = '<div class="zpanel"><div class="zcap">Увеличенный просмотр — нажмите в любом месте, чтобы закрыть</div><div class="zbody"></div></div>';
  document.body.appendChild(ov);
  function close() { ov.classList.remove('open'); ov.querySelector('.zbody').innerHTML = ''; }
  ov.addEventListener('click', close);
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });
  function zoomable(el) {
    el.setAttribute('title', 'Нажмите — увеличить');
    el.addEventListener('click', function (e) {
      if (ov.contains(e.target) || ov.classList.contains('open')) return;
      var c = el.cloneNode(true);
      c.removeAttribute('title');
      ov.querySelector('.zbody').innerHTML = '';
      ov.querySelector('.zbody').appendChild(c);
      ov.classList.add('open');
    });
  }
  document.querySelectorAll('.sheet table, .sheet .scheme').forEach(zoomable);
})();
