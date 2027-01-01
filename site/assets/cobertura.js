/* Página de Cobertura: administradoras completas, fallas y campos faltantes. */
'use strict';

const SIN_DATO = 'sin dato';
const CAMPOS = ['comision', 'categoria', 'riesgo', 'plazo', 'inversion_minima'];
const ETIQUETAS = { comision: 'Comisión', categoria: 'Categoría', riesgo: 'Riesgo', plazo: 'Plazo', inversion_minima: 'Inversión mínima' };
const $ = (id) => document.getElementById(id);

function fmtCampo(c) {
  if (!c || c.estado !== 'ok' || c.valor === null) return `<span class="sin-dato">${SIN_DATO}</span>`;
  const url = c.url || '';
  const txt = c.texto;
  const interior = url ? `<a href="${encodeURI(url)}" target="_blank" rel="noopener">${txt}</a>` : txt;
  const tooltip = [url ? 'Ficha: ' + url : '', c.fecha_dato ? 'Fecha: ' + c.fecha_dato : '',
    c.evidencia ? 'Evidencia: ' + c.evidencia : ''].filter(Boolean).join('\n');
  return `<span class="dato" title="${tooltip.replace(/"/g, '&quot;')}">${interior}</span>`;
}

function estadoBadge(e) {
  if (e.estado_fichas === 'ok' || e.estado_fichas === 'con_fallos') {
    const cls = e.estado_fichas === 'con_fallos' ? 'alerta' : 'ok';
    const txt = e.estado_fichas === 'con_fallos' ? 'Con fallas' : 'Fichas leídas';
    return `<span class="etiqueta-estado ${cls}">${txt}</span>`;
  }
  if (e.estado_fichas === 'fallo' || e.estado_fichas === 'sin_fichas') {
    return `<span class="etiqueta-estado fallo">${e.estado_fichas === 'fallo' ? 'Descarga falló' : 'Sin fichas legibles'}</span>`;
  }
  return `<span class="etiqueta-estado neutro">Sin configurar</span>`;
}

function render(rows) {
  const tbody = document.querySelector('#tabla tbody');
  tbody.innerHTML = rows.map(e => {
    const links = [];
    if (e.sitio_oficial) links.push(`<a href="${encodeURI(e.sitio_oficial)}" target="_blank" rel="noopener">Sitio</a>`);
    (e.paginas_fichas || []).slice(0, 3).forEach((u, i) =>
      links.push(`<a href="${encodeURI(u)}" target="_blank" rel="noopener">Fichas ${i + 1}</a>`));
    const faltantes = (e.faltantes || []).map(c => ETIQUETAS[c] || c);
    const avisos = [];
    if (faltantes.length) avisos.push(`Faltan: ${faltantes.join(', ')}`);
    if (e.fallos) avisos.push(`${e.fallos} fallos de lectura/descarga`);
    return `<tr>
      <td><strong>${e.nombre}</strong>${e.notas ? `<br><small class="sin-dato">${e.notas.slice(0, 180)}</small>` : ''}</td>
      <td>${e.activa ? '<span class="etiqueta-estado ok">Activa</span>' : '<span class="etiqueta-estado neutro">Histórica</span>'}<br><small>${e.desde || '?'} a ${e.hasta || '?'}</small></td>
      <td class="num">${e.fondos_ultima_fecha} / ${e.fondos_12m}</td>
      <td>${e.tanda ? 'Tanda ' + e.tanda : '—'}</td>
      <td class="num">${e.fichas_leidas || 0}</td>
      ${CAMPOS.map(c => `<td>${fmtCampo((e.resumen || {})[c])}</td>`).join('')}
      <td>${avisos.length ? '<span class="etiqueta-estado alerta">' + avisos.join(' · ') + '</span>' : '<span class="etiqueta-estado ok">Completo</span>'}</td>
      <td>${links.length ? links.join('<br>') : '<span class="sin-dato">sin enlaces</span>'}</td>
    </tr>`;
  }).join('');
  $('contador').textContent = `(${rows.length} de ${cobertura.length})`;
}

let cobertura = [];
function aplicar() {
  const vista = $('f-vista').value;
  const q = $('f-texto').value.trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  const rows = cobertura.filter(e => {
    if (vista === 'activas' && !e.activa) return false;
    if (vista === 'con_fallas' && !(e.fallos > 0 || e.estado_fichas === 'fallo')) return false;
    if (vista === 'con_faltantes' && !(e.faltantes || []).length) return false;
    if (vista === 'sin_configurar' && e.en_config) return false;
    if (q && !e.nombre.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').includes(q)) return false;
    return true;
  });
  render(rows);
}

function cargar(datos) {
  cobertura = datos.cobertura || [];
  const m = datos.meta || {};
  const activas = cobertura.filter(e => e.activa).length;
  const configuradas = cobertura.filter(e => e.en_config).length;
  const conFallas = cobertura.filter(e => e.fallos > 0 || e.estado_fichas === 'fallo').length;
  $('tarjetas').innerHTML = [
    ['Entidades en el histórico', cobertura.length],
    ['Entidades activas', activas],
    ['Con fichas configuradas', configuradas],
    ['Con fallas registradas', conFallas],
    ['Fondos con ficha vinculada', m.con_ficha_asociada ?? 0],
  ].map(([et, n]) => `<div class="tarjeta"><div class="numero">${n}</div><div class="etiqueta">${et}</div></div>`).join('');

  const avisos = m.avisos || [];
  $('avisos').innerHTML = avisos.length
    ? avisos.slice(0, 12).map(a => `<div class="aviso"><code>${a.tipo}</code> · ${a.fecha} · ${a.origen}: ${a.detalle} <em>(${a.accion})</em></div>`).join('')
    : '<p class="sin-dato">No hay avisos de fallas registrados en la última ejecución.</p>';

  ['f-vista', 'f-texto'].forEach(id => $(id).addEventListener('input', aplicar));
  aplicar();
}

fetch('data/site.json')
  .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
  .then(cargar)
  .catch(e => {
    document.querySelector('#tabla tbody').innerHTML =
      `<tr><td colspan="12">No se pudo cargar data/site.json (${e.message}).</td></tr>`;
  });
