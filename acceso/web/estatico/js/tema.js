// Se carga antes que los estilos para que la página no parpadee al abrir de noche.
(() => {
  const tema = localStorage.getItem('tema');
  if (tema) document.documentElement.dataset.tema = tema;
})();
