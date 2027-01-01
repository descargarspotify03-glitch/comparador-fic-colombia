/* Comparador de FIC: lógica estática, sin llamadas a IA ni a APIs en el navegador. */
'use strict';

const SIN_DATO = 'sin dato';
let todos = [];
let filtrados = [];
let limite = 250;

const $ = (id) => document.getElementById(id);
const fmtPct = (v) => (v === null || v === undefined || v === '' ? SIN_DATO : Number(v).toFixed(2) + '%');
const fmtNum = (v, dec = 2) => (v === null || v === undefined || v === '' ? SIN_DATO :
  Number(v).toLocaleString('es-CO', { minimumFractionDigits: dec, maximumFractionDigits: dec }));
const fmtFecha = (s) => (s ? String(s).slice(0, 10) : SIN_DATO);

function campoCelda(campo, formato) {
  if (!campo || campo.estado !== 'ok' || campo.valor === null || campo.valor === undefined) {
    return `<span class="sin-dato">${SIN_DATO}</span>`;
  }
  const texto = formato ? formato(campo.valor, campo.texto) : campo.texto;
  const url = campo.url || '';
  const tooltip = [
    url ? 'Ficha: ' + url : '',
    campo.fecha_dato ? 'Fecha del dato: ' + campo.fecha_dato : '',
    campo.evidencia ? 'Evidencia: ' + campo.evidencia : '',
  ].filter(Boolean).join('\n');
  const interior = url
    ? `<a href="${encodeURI(url)}" target="_blank" rel="noopener">${texto}</a>`
    : texto;
  return `<span class="dato" title="${tooltip.replace(/"/g, '&quot;')}">${interior}</span>`;
}

function llenarSelect(id, valores) {
  const sel = $(id);
  const previo = sel.value;
  sel.innerHTML = '<option value="">Todas</option>' +
    valores.map(v => `<option value="${v.replace(/"/g, '&quot;')}">${v}</option>`).join('');
  sel.value = previo;
}

function unicos(fn) {
  return [...new Set(todos.map(fn).filter(v => v !== null && v !== undefined && v !== ''))].sort((a, b) =>
    String(a).localeCompare(String(b), 'es'));
}

function aplicarFiltros() {
  const q = $('f-texto').value.trim().toLowerCase();
  const norm = (s) => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const nq = norm(q);
  const admin = $('f-admin').value;
  const cat = $('f-categoria').value;
  const subtipo = $('f-subtipo').value;
  const riesgo = $('f-riesgo').value;
  const plazo = $('f-plazo').value;
  const soloCom = $('f-solo-comision').checked;

  filtrados = todos.filter(f => {
    if (admin && f.administradora !== admin) return false;
    if (cat && (f.ficha.categoria || {}).valor !== cat) return false;
    if (subtipo && f.subtipo !== subtipo) return false;
    if (riesgo && (f.ficha.riesgo || {}).valor !== riesgo) return false;
    if (plazo && (f.ficha.plazo || {}).valor !== plazo) return false;
    if (soloCom && !((f.ficha.comision || {}).estado === 'ok')) return false;
    if (nq && !norm(f.nombre + ' ' + f.administradora + ' ' + f.subtipo + ' ' + f.codigo_negocio).includes(nq)) return false;
    return true;
  });

  const [clave, dir] = $('f-orden').value.split('-');
  const mult = dir === 'asc' ? 1 : -1;
  const valor = (f) => {
    if (clave.startsWith('ficha.')) return (f.ficha[clave.slice(6)] || {}).valor;
    return f[clave];
  };
  filtrados.sort((a, b) => {
    const x = valor(a), y = valor(b);
    if (x === null || x === undefined) return 1;
    if (y === null || y === undefined) return -1;
    if (typeof x === 'number' && typeof y === 'number') return (x - y) * mult;
    return String(x).localeCompare(String(y), 'es') * mult;
  });
  limite = 250;
  render();
}

function render() {
  const tbody = document.querySelector('#tabla tbody');
  const subset = filtrados.slice(0, limite);
  tbody.innerHTML = subset.map(f => {
    const ficha = f.ficha || {};
    const fichaLink = f.ficha_url
      ? `<a href="${encodeURI(f.ficha_url)}" target="_blank" rel="noopener">Ver PDF</a><br><small>${fmtFecha(f.ficha_fecha)}</small>`
      : '<span class="sin-dato">sin ficha vinculada</span>';
    return `<tr>
      <td>${f.administradora}</td>
      <td>${f.nombre}<br><small class="sin-dato">Participación ${f.tipo_participacion || '?'} · código ${f.codigo_negocio || '?'}</small></td>
      <td>${campoCelda(ficha.categoria)}</td>
      <td>${campoCelda(ficha.riesgo)}</td>
      <td>${campoCelda(ficha.plazo)}</td>
      <td class="num">${campoCelda(ficha.comision, (v, t) => t)}</td>
      <td class="num">${fmtPct(f.rentabilidad_anual)}</td>
      <td class="num">${fmtPct(f.rentabilidad_mensual)}</td>
      <td class="num">${campoCelda(ficha.inversion_minima, (v, t) => t)}</td>
      <td class="num">${fmtNum(f.valor_unidad)}</td>
      <td>${fichaLink}</td>
    </tr>`;
  }).join('');
  $('contador').textContent = `(${filtrados.length} de ${todos.length})`;
  $('paginacion').innerHTML = filtrados.length > limite
    ? `<button type="button" class="atajo" id="mas">Mostrar 250 más</button>`
    : (filtrados.length ? 'Fin de los resultados' : 'No hay fondos para estos filtros.');
  const mas = $('mas');
  if (mas) mas.onclick = () => { limite += 250; render(); };
}

function cargar(datos) {
  todos = datos.fondos || [];
  const m = datos.meta || {};
  $('tarjetas').innerHTML = [
    ['Fecha de corte', fmtFecha(m.fecha_corte)],
    ['Fondos publicados', m.total_fondos ?? 0],
    ['Administradoras en la fecha', m.total_administradoras ?? 0],
    ['Fondos con ficha vinculada', m.con_ficha_asociada ?? 0],
    ['Actualizado (datos)', (m.actualizado_diario || '').replace('T', ' ').replace('Z', ' UTC')],
  ].map(([etiqueta, numero]) =>
    `<div class="tarjeta"><div class="numero">${numero}</div><div class="etiqueta">${etiqueta}</div></div>`).join('');
  $('fuentes').innerHTML = `Fuente de rentabilidades: <a href="${m.fuente}" target="_blank" rel="noopener">datos.gov.co · qhpu-8ixx</a>. ` +
    `Actualización de fichas: ${(m.actualizado_fichas || 'sin ejecutar').replace('T', ' ').replace('Z', ' UTC')}. ` +
    `Ver la <a href="cobertura.html">página de Cobertura</a> para revisar fallas y campos faltantes.`;

  llenarSelect('f-admin', unicos(f => f.administradora));
  llenarSelect('f-categoria', unicos(f => (f.ficha.categoria || {}).texto).filter(t => t !== SIN_DATO));
  llenarSelect('f-subtipo', unicos(f => f.subtipo));
  llenarSelect('f-riesgo', unicos(f => (f.ficha.riesgo || {}).texto).filter(t => t !== SIN_DATO));
  llenarSelect('f-plazo', unicos(f => (f.ficha.plazo || {}).texto).filter(t => t !== SIN_DATO));

  const evt = () => aplicarFiltros();
  ['f-texto', 'f-admin', 'f-categoria', 'f-subtipo', 'f-riesgo', 'f-plazo', 'f-solo-comision', 'f-orden']
    .forEach(id => $(id).addEventListener('input', evt));

  $('atajo-renta-fija').onclick = () => {
    $('f-categoria').value = 'Renta fija';
    $('f-orden').value = 'ficha.comision-asc';
    $('f-solo-comision').checked = true;
    $('f-texto').value = '';
    $('f-admin').value = '';
    $('f-subtipo').value = '';
    $('f-riesgo').value = '';
    $('f-plazo').value = '';
    aplicarFiltros();
  };
  $('atajo-con-ficha').onclick = () => {
    $('f-texto').value = '';
    ['f-admin', 'f-categoria', 'f-subtipo', 'f-riesgo', 'f-plazo'].forEach(id => $(id).value = '');
    $('f-solo-comision').checked = true;
    aplicarFiltros();
  };
  $('atajo-limpiar').onclick = () => {
    $('f-texto').value = '';
    ['f-admin', 'f-categoria', 'f-subtipo', 'f-riesgo', 'f-plazo'].forEach(id => $(id).value = '');
    $('f-solo-comision').checked = false;
    $('f-orden').value = 'ficha.comision-asc';
    aplicarFiltros();
  };
  aplicarFiltros();
}

fetch('data/site.json')
  .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
  .then(cargar)
  .catch(e => {
    $('tabla').querySelector('tbody').innerHTML =
      `<tr><td colspan="11">No se pudo cargar data/site.json (${e.message}).</td></tr>`;
  });
