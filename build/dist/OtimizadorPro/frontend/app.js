const profileNames={
  silent:'Silencioso',
  balanced:'Equilibrado',
  gamer:'Desempenho',
  turbo:'Máximo'
}
;
const series={
  cpu:[],
  gpu:[],
  ram:[],
  disk:[]
}
;
let polling = false,
toastTimer = null,
lastSnapshot = null,
diskResults = {
}
,
usbSchema = null;
let usbWasBusy = false,
diskScanReady = false,
uiZoom = 1,
powerSliderDirty = false;
let snapshotTimer = null,
usbStatusTimer = null;
let choosingDownload = false;
let cancelRequested = false;
let readingUsbStatus = false;
let lastFinishedUsbTask = null;
const chartRange = 60;
const profileDescriptions={
  silent:'Plano Economizador do Windows. A resposta das ventoinhas continua sob controle do fabricante.',
  balanced:'Plano Equilibrado do Windows para uso diário. Use este perfil para restaurar a configuração recomendada.',
  gamer:'Plano de alto desempenho e política térmica ativa do Windows. Não força a rotação física das ventoinhas.',
  turbo:'Ativa o plano de alto desempenho disponível no Windows. Você escolhe o limite de potência no console da GPU.'
}
;
const $=id=>document.getElementById(id);
const fmt=(n,d=1)=>n!==null&&n!==undefined&&Number.isFinite(Number(n))?Number(n).toFixed(d):'--';
function toast(message,type='success'){
  const el=$('toast');
  el.textContent=message;
  el.className='toast show '+type;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>el.className='toast',3600)
}
function setText(id,value){
  const el=$(id);
  if(el)el.textContent=value
}
function updateClock(){
  setText('clock',new Intl.DateTimeFormat('pt-BR',{
    hour:'2-digit',minute:'2-digit',second:'2-digit'
  }
  ).format(new Date()))
}
function clamp(value,min=0,max=100){
  return Math.max(min,Math.min(max,Number(value)||0))
}
function setGauge(id,value){
  const el=$(id);
  if(!el)return;
  el.style.strokeDashoffset=String(314.16*(1-clamp(value)/100))
}
function renderMetric(key){
  const visible=series[key].slice(-chartRange);
  const svg=$(key+'Chart');
  if(!svg||!visible.length)return;
  const w=220,
  h=48,
  max=key === 'disk' ? Math.max(10,...visible)*1.16 : 100;
  const coords=visible.map((v,i)=>{
    const x=w-((visible.length-1-i)/Math.max(1,chartRange-1))*w;const y=h-4-(clamp(v,0,max)/max)*(h-9);return [x,y]
  }
  );
  const line=coords.map((p,i)=>(i?'L':'M')+p[0].toFixed(1)+','+p[1].toFixed(1)).join(' ');
  const area=line+' L'+coords[coords.length-1][0]+','+h+' L'+coords[0][0]+','+h+' Z';
  svg.innerHTML = `<path class="spark-area" d="${area}"></path><path class="spark-line" d="${line}"></path><circle class="spark-end" cx="${coords[coords.length - 1][0]}" cy="${coords[coords.length - 1][1]}" r="2.6"></circle>`;
}
function setMetric(key,value){
  const points=series[key];
  points.push(Number(value)||0);
  if(points.length>300)points.shift();
  renderMetric(key)
}
function compactName(value,max=23){
  const text=String(value||"");
  return text.length>max?text.slice(0,max-1)+"…":text
}
function setProfile(profile){
  document.querySelectorAll('.profile-option').forEach(btn=>btn.classList.toggle('selected',btn.dataset.profile===profile));
  setText('profileLabel',profileNames[profile]||'Selecione um perfil');
  setText('profileDescription',profileDescriptions[profile]||'Escolha um perfil para ver o que ele altera no Windows.')
}
const renderedLists = new Map();
function listChanged(key, items) {
  const signature = JSON.stringify(items);
  if (renderedLists.get(key) === signature) return false;
  renderedLists.set(key, signature);
  return true;
}
function renderProcesses(items){
  if (!listChanged('processes', items)) return;
  const root=$('processList');
  if(!items||!items.length){
    root.innerHTML = '<div class="process-empty">Nenhum processo ativo disponível.</div>';
    return
  }
  root.innerHTML = items.map(item => `
    <div class="process-row">
      <span class="process-name" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</span>
      <span>CPU ${fmt(item.cpu_pct, 1)}%</span>
      <span>RAM ${fmt(item.memory_mb, 0)} MB</span>
    </div>
  `).join('');
}
function escapeHtml(value){
  return String(value??'').replace(/[&<>"']/g,ch=>({
    '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
  }
  [ch]))
}
function renderSnapshot(data) {
  if (!data || !data.ready) return;
  lastSnapshot = data;
  if (data.gpu?.tuning) showGpuTuning(data.gpu.tuning);
  const cpu = data.cpu || {
  }
  ;
  const gpu = data.gpu || {
  }
  ;
  const ram = data.ram || {
  }
  ;
  const disk = data.disk || {
  }
  ;
  const components = data.components || {
  }
  ;
  const cpuPct = clamp(cpu.percent);
  const gpuPct = gpu.utilization_pct == null ? null : clamp(gpu.utilization_pct);
  const ramPct = clamp(ram.percent);
  const diskRate = (Number(disk.read_mbps) || 0) + (Number(disk.write_mbps) || 0);
  const gpuDevices = Array.isArray(components.gpus) && components.gpus.length
  ? components.gpus
  : (gpu.name ? [{
    name: gpu.name, type: gpu.vendor === 'NVIDIA' ? 'Dedicada' : 'Tipo não identificado' 
  }
  ] : []);
  setText('cpuValue', fmt(cpuPct, 1));
  setText('cpuCaption', (components.cpu_name || cpu.name || 'Processador') + ' · ' + fmt(cpu.current_ghz, 2) + ' GHz');
  $('cpuCaption').title = components.cpu_name || cpu.name || '';
  setMetric('cpu', cpuPct);
  setText('cpuGaugeValue', fmt(cpuPct, 0));
  setGauge('cpuGauge', cpuPct);
  setText('gpuValue', gpuPct === null ? 'N/D' : fmt(gpuPct, 1));
  const gpuCaption = gpuDevices.map(item => item.name + ' · ' + item.type.toLowerCase()).join(' + ') || 'GPU não identificada';
  setText('gpuCaption', gpuCaption);
  $('gpuCaption').title = gpuDevices.map(item => item.name + ' · ' + item.type).join(' | ');
  setMetric('gpu', gpuPct || 0);
  setText('gpuGaugeValue', gpuPct === null ? 'N/D' : fmt(gpuPct, 0));
  setGauge('gpuGauge', gpuPct || 0);
  setText('ramCaption', fmt(ram.used_gb, 1) + ' de ' + fmt(ram.total_gb, 1) + ' GB em uso');
  setMetric('ram', ramPct);
  setText('memoryGaugeValue', fmt(ram.used_gb, 1));
  setText('memoryGaugeHint', fmt(ram.total_gb, 1) + ' GB TOTAL');
  setGauge('memoryGauge', ramPct);
  setText('diskValue', fmt(diskRate, 1));
  setText('diskCaption', 'Leitura ' + fmt(disk.read_mbps, 1) + ' · gravação ' + fmt(disk.write_mbps, 1) + ' MB/s');
  setMetric('disk', diskRate);
  setText('cpuGaugeHint', fmt(cpu.current_ghz, 2) + ' GHz');
  setText('gpuGaugeHint', gpu.temp_c ? fmt(gpu.temp_c, 0) + ' °C' : 'CARGA ATUAL');
  setText('cpuName', components.cpu_name || cpu.name || 'Processador não identificado');
  setText('cpuFrequency', fmt(cpu.current_ghz, 2) + ' GHz');
  setText('cpuCores', (cpu.cores_physical || '--') + ' / ' + (cpu.cores_logical || '--'));
  setText('ramFrequency', components.ram_frequency_label || 'Frequência não informada pelo firmware');
  const modules = components.ram_modules || [];
  if (listChanged('ramModules', modules)) $('ramModules').innerHTML = modules.length ? modules.map(item => {
    const label = [item.name, item.manufacturer, item.part_number].filter(Boolean).join(' · ');
    const detail = fmt(item.capacity_gb, 0) + ' GB ' + item.type + (item.speed_mhz ? ' · ' + item.speed_mhz + ' MHz' : '');
    return `
      <div class="module-row">
        <span title="${escapeHtml(label)}">${escapeHtml(label)}</span>
        <strong>${escapeHtml(detail)}</strong>
      </div>
    `;
  }
  ).join('') : '<span>Módulos físicos não identificados.</span>';
  if (listChanged('gpuName', gpuDevices)) $('gpuName').innerHTML = gpuDevices.length ? gpuDevices.map(item => {
    const typeClass = item.type === 'Integrada' ? 'integrated' : item.type === 'Dedicada' ? 'dedicated' : '';
    return `
      <span class="component-name">
        <span class="device-type ${typeClass}">${escapeHtml(item.type)}</span>
        <span title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</span>
      </span>
    `;
  }
  ).join('') : 'GPU não detectada';
  setText('ramUsed', fmt(ram.used_gb, 2) + ' GB');
  setText('ramFree', fmt(ram.free_gb, 2) + ' GB');
  setText('ramTotal', fmt(ram.total_gb, 2) + ' GB');
  setText('ramPercentText', fmt(ramPct, 0) + '%');
  $('ramProgress').style.width = ramPct + '%';
  const hasNvidiaSensors = gpu.vendor === 'NVIDIA';
  $('gpuTemp').innerHTML = hasNvidiaSensors && gpu.temp_c != null ? `${escapeHtml(fmt(gpu.temp_c, 0))}<small>°C</small>` : 'N/D';
  setText('gpuTempHint', hasNvidiaSensors && gpu.temp_c != null ? 'Temperatura reportada pelo driver' : 'Sensor não fornecido pelo dispositivo');
  $('gpuClock').innerHTML = hasNvidiaSensors && gpu.gpu_clock_mhz != null ? `${escapeHtml(fmt(gpu.gpu_clock_mhz, 0))}<small>MHz</small>` : 'N/D';
  $('gpuMemClock').innerHTML = hasNvidiaSensors && gpu.mem_clock_mhz != null ? `${escapeHtml(fmt(gpu.mem_clock_mhz, 0))}<small>MHz</small>` : 'N/D';
  const fanAvailable = gpu.fan_pct != null && gpu.fan_pct >= 0;
  $('fanPercent').innerHTML = fanAvailable ? `${escapeHtml(fmt(gpu.fan_pct, 0))}<small>%</small>` : 'N/D';
  setText('fanGaugeValue', fanAvailable ? fmt(gpu.fan_pct, 0) : 'N/D');
  setText('fanGaugeUnit', fanAvailable ? '%' : '');
  setGauge('fanGauge', fanAvailable ? gpu.fan_pct : 0);
  setText('fanGaugeHint', fanAvailable ? 'VENTOINHA DA GPU · %' : hasNvidiaSensors ? 'DRIVER NÃO REPORTOU A VELOCIDADE' : 'GPU NVIDIA NÃO DETECTADA');
  const supportsPower = hasNvidiaSensors && gpu.supports_oc;
  const slider = $('powerSlider');
  const applyPower = $('applyPower');
  if (supportsPower) {
    slider.disabled = false;
    slider.min = Math.ceil(gpu.power_min_watts || 30);
    slider.max = Math.floor(gpu.power_max_watts || 350);
    const serverLimit = Number(gpu.power_limit_watts);
    const currentLimit = Number.isFinite(serverLimit) && serverLimit > 0 ? serverLimit : Number(slider.max);
    if (powerSliderDirty && Math.abs(currentLimit - Number(slider.value)) < 1) powerSliderDirty = false;
    if (!powerSliderDirty && document.activeElement !== slider) {
      slider.value = Math.max(Number(slider.min), Math.min(Number(slider.max), currentLimit));
    }
    setText('powerValue', Math.round(slider.value) + ' W');
    applyPower.disabled = false;
    setText('powerDescription', 'Faixa suportada: ' + slider.min + '–' + slider.max + ' W · limite atual ' + fmt(gpu.power_limit_watts, 0) + ' W.');
  }
  else {
    powerSliderDirty = false;
    slider.disabled = true;
    applyPower.disabled = true;
    setText('powerValue', 'N/D');
    setText('powerDescription', 'Este controle requer uma GPU NVIDIA com suporte do driver.');
  }
  setText('systemStatus', 'Sistema monitorado');
  if (data.profile) setProfile(data.profile);
  renderProcesses(data.processes || []);
}
async function poll(){
  if(polling||!window.pywebview?.api)return;
  polling=true;
  try{
    const data=await window.pywebview.api.get_snapshot();
    renderSnapshot(data);
  }
  catch(error){
    setText('systemStatus','Reconectando…')
  }
  finally{
    polling=false
  }
}
async function applyProfile(button){
  document.querySelectorAll('.profile-option').forEach(item=>item.disabled=true);
  try{
    const result=await window.pywebview.api.apply_profile(button.dataset.profile);
    if(result.ok){
      setProfile(result.profile);
      toast(result.message)
    }
    else toast(result.message,'error')
  }
  catch(error){
    toast('Não foi possível aplicar o perfil.','error')
  }
  finally{
    document.querySelectorAll('.profile-option').forEach(item=>item.disabled=false)
  }
}
async function cleanMemory() {
  const options = {
  }
  ;
  document.querySelectorAll('[data-memory]').forEach(box => {
    options[box.dataset.memory] = box.checked;
  }
  );
  if (!Object.values(options).some(Boolean)) {
    toast('Marque pelo menos um item de memória.', 'error');
    return;
  }
  const button = $('cleanMemory');
  button.disabled = true;
  button.textContent = 'Otimizando…';
  setText('memoryStatus', 'Aguarde enquanto o Windows executa a limpeza.');
  try {
    const result = await window.pywebview.api.clean_memory(options);
    const delta = (result.delta_mb > 0 ? '+' : '') + fmt(result.delta_mb, 1);
    setText('memoryBefore', fmt(result.before.free_gb, 2) + ' GB');
    setText('memoryAfter', fmt(result.ram.free_gb, 2) + ' GB');
    setText('memoryDelta', delta + ' MB');
    setText('memoryDetails', result.details.join(' '));
    $('memoryResult').hidden = false;
    $('memoryDetails').hidden = false;
    setText('memoryStatus', result.ok ? 'Limpeza concluída.' : 'Limpeza concluída com falhas.');
    $('memoryStatus').classList.toggle('memory-warning', !result.ok);
    toast(result.ok ? 'Limpeza concluída.' : 'Limpeza concluída com falhas.', result.ok ? undefined : 'error');
    if (result.ram) renderSnapshot({
      ...lastSnapshot, ready: true, ram: result.ram 
    }
    );
  }
  catch (error) {
    $('memoryStatus').classList.add('memory-warning');
    setText('memoryStatus', 'Falha ao executar a limpeza.');
    toast('Não foi possível concluir a otimização de memória.', 'error');
  }
  finally {
    button.disabled = false;
    button.textContent = '✳ Otimizar memória';
  }
}
async function loadDiskTargets() {
  try {
    const items = await window.pywebview.api.get_disk_targets();
    $('diskTargets').innerHTML = items.map(item => `
      <div class="disk-item">
        <label class="check-option">
          <input type="checkbox" data-disk="${escapeHtml(item.key)}" ${item.default_selected ? 'checked' : ''}>
          <span title="${escapeHtml(item.description)}">${escapeHtml(item.name)}</span>
        </label>
        <span class="disk-help" title="${escapeHtml(item.description)}">${escapeHtml(item.description)}</span>
        <small data-size="${escapeHtml(item.key)}">Aguardando análise</small>
      </div>
    `).join('');
    document.querySelectorAll('[data-disk]').forEach(box => box.addEventListener('change', updateDiskSelection));
    updateDiskSelection();
  }
  catch (error) {
    $('diskTargets').innerHTML = '<div class="process-empty">Não foi possível carregar as categorias de limpeza.</div>';
  }
}
function updateDiskSelection(){
  const selected=[...document.querySelectorAll('[data-disk]:checked')],
  emptyRecycle=$('emptyRecycle').checked,
  items=diskResults.items||{
  }
  ;
  const bytes=selected.reduce((sum,box)=>sum+(Number(items[box.dataset.disk]?.bytes)||0),0),
  files=selected.reduce((sum,box)=>sum+(Number(items[box.dataset.disk]?.files)||0),0);
  if(!diskScanReady){
    setText('diskSelectionSummary','Analise as categorias para estimar a seleção antes de limpar.');
    $('cleanDisk').disabled=true;
    return
  }
  let summary=selected.length+' categoria(s) · '+formatBytes(bytes)+' · '+files+' arquivo(s) estimados';
  if(emptyRecycle)summary+=' · inclui Lixeira (tamanho não estimado)';
  setText('diskSelectionSummary',summary);
  $('cleanDisk').disabled=!selected.length&&!emptyRecycle
}
async function scanDisk(silent=false){
  const button=$('scanDisk');
  button.disabled=true;
  button.textContent='Analisando…';
  if(!silent)setText('diskStatus','Analisando pastas temporárias e caches.');
  try{
    diskResults=await window.pywebview.api.scan_disk();
    Object.entries(diskResults.items||{
    }
    ).forEach(([key,item])=>{
      const label=document.querySelector('[data-size="'+CSS.escape(key)+'"]');if(label)label.textContent=fmt(item.mb,1)+' MB · '+item.files+' arquivos'
    }
    );
    setText('diskTotal',formatBytes(diskResults.total_bytes||0));
    diskScanReady=true;
    if(!silent){
      setText('diskStatus','Análise concluída · '+(diskResults.total_files||0)+' arquivos encontrados.');
      toast('Análise de armazenamento concluída.')
    }
  }
  catch(error){
    diskScanReady=false;
    setText('diskStatus','Não foi possível concluir a análise.');
    if(!silent)toast('Falha ao analisar o armazenamento.','error')
  }
  finally{
    button.disabled=false;
    button.textContent='⌕ Analisar';
    updateDiskSelection()
  }
}
function formatBytes(bytes){
  const n=Number(bytes)||0;
  if(n>=1024**3)return (n/1024**3).toFixed(2)+' GB';
  if(n>=1024**2)return (n/1024**2).toFixed(1)+' MB';
  return (n/1024).toFixed(1)+' KB'
}
async function cleanDisk() {
  const keys = [...document.querySelectorAll('[data-disk]:checked')].map(box => box.dataset.disk);
  const emptyRecycle = $('emptyRecycle').checked;
  if (!diskScanReady) {
    toast('Analise as categorias antes de limpar.', 'error');
    return;
  }
  if (!keys.length && !emptyRecycle) {
    toast('Selecione pelo menos um item para limpar.', 'error');
    return;
  }
  const button = $('cleanDisk');
  button.disabled = true;
  button.textContent = 'Limpando…';
  setText('diskStatus', 'Aguardando confirmação e removendo os itens selecionados.');
  try {
    const result = await window.pywebview.api.clean_disk(keys, emptyRecycle);
    if (result.cancelled) {
      setText('diskStatus', 'Limpeza cancelada.');
      toast(result.message || 'Limpeza cancelada.');
      return;
    }
    const recycleStatus = result.recycle_bin_requested && !result.recycle_bin_emptied ? ' · a Lixeira não pôde ser esvaziada' : '';
    setText('diskStatus', (result.partial ? 'Limpeza parcial' : 'Limpeza concluída') + ' · ' +
    formatBytes(result.freed_bytes) + ' liberados · ' + result.deleted_files + ' arquivos removidos · ' +
    (result.failed_files || 0) + ' falhas' + recycleStatus + '.');
    toast(result.partial ? 'A limpeza terminou com alguns itens que não puderam ser removidos.' : 'Limpeza de armazenamento concluída.', result.partial ? 'error' : 'success');
    await scanDisk(true);
  }
  catch (error) {
    setText('diskStatus', 'Não foi possível concluir a limpeza.');
    toast('Falha ao limpar o armazenamento.', 'error');
  }
  finally {
    button.textContent = 'Limpar selecionados';
    updateDiskSelection();
  }
}
function usbOptions() {
  const values = {
  }
  ;
  document.querySelectorAll('[data-usb-option]').forEach(box => {
    values[box.dataset.usbOption] = box.checked;
  }
  );
  const network = window._usbNetworkDrivers || null;
  const video = window._usbVideoDrivers || null;
  values.install_network_driver = !!network;
  values.install_video_driver = !!video;
  values.network_driver_folder = network?.path || '';
  values.video_driver_folder = video?.path || '';
  values.win_version = $('usbWinVersion').value;
  values.username = $('usbUsername').value;
  values.password = $('usbPassword').value;
  values.computer_name = $('usbComputerName').value;
  values.iso_sha256 = $('isoSha256').value.trim();
  values.winget_apps = [...document.querySelectorAll('[data-winget-id]:checked')].map(box => box.dataset.wingetId);
  values.custom_winget = $('customWinget').value;
  return values;
}
function renderUsbSchema(schema){
  usbSchema=schema;
  const groups = $('usbSettingsGroups');
  const apps = $('wingetGroups');
  groups.innerHTML = (schema.groups || []).map(group => `
    <div class="usb-setting-group">
      <h4>${escapeHtml(group.title)}</h4>
      ${group.items.map(item => `
        <label class="usb-check ${item.danger ? 'danger' : ''}">
          <input type="checkbox" data-usb-option="${escapeHtml(item.key)}" ${item.default ? 'checked' : ''}>
          <span>${escapeHtml(item.label)}</span>
        </label>
      `).join('')}
    </div>
  `).join('');
  apps.innerHTML = (schema.apps || []).map(group => `
    <div class="winget-category">
      <h5>${escapeHtml(group.category)}</h5>
      ${group.items.map(item => `
        <label class="usb-check">
          <input type="checkbox" data-winget-id="${escapeHtml(item[1])}" ${item[2] ? 'checked' : ''}>
          <span>${escapeHtml(item[0])}</span>
        </label>
      `).join('')}
    </div>
  `).join('');
}
async function loadUsbSchema(){
  try{
    renderUsbSchema(await window.pywebview.api.get_usb_schema())
  }
  catch(error){
    $('usbSettingsGroups').textContent='Não foi possível carregar as opções.'
  }
}
function selectedDrive(){
  return (window._usbDrives||[]).find(item=>item.path===$('usbDrive').value)||null
}
function updateUsbButtons(){
  const drive=!!selectedDrive(),
  busy=choosingDownload || !!window._usbStatus?.busy,
  iso=!!$('isoPath').value;
  $('formatUsb').disabled=!drive||busy;
  $('injectUsb').disabled=!drive||busy;
  $('createUsb').disabled=!drive||!iso||busy;
  $('browseIso').disabled=busy;
  $('refreshUsb').disabled=busy;
  $('downloadIso').disabled=busy;
  document.querySelectorAll('[data-catalog-id]').forEach(button => {
    button.disabled = busy;
    const active = window._usbStatus?.busy && window._usbStatus.catalog_id === button.dataset.catalogId;
    button.classList.toggle('is-downloading', Boolean(active));
  });
  ['selectNetworkDrivers',
  'selectVideoDrivers',
  'clearNetworkDrivers',
  'clearVideoDrivers'].forEach(id=>{
    const el=$(id);if(el)el.disabled=busy
  }
  )
}
async function refreshUsbDrives(){
  const button=$('refreshUsb');
  button.disabled=true;
  try{
    const drives=await window.pywebview.api.get_usb_drives();
    window._usbDrives=drives||[];
    const select=$('usbDrive'),
    prior=select.value;
    const emptyLabel = drives.length ? 'Selecione o pendrive de destino' : 'Nenhum pendrive encontrado';
    select.innerHTML = `
      <option value="">${emptyLabel}</option>
      ${drives.map(item => `
        <option value="${escapeHtml(item.path)}">${escapeHtml(`${item.letter} · ${item.total_gb} GB · ${item.name}`)}</option>
      `).join('')}
    `;
    if(window._usbDrives.some(item=>item.path===prior))select.value=prior;
    updateDriveInfo();
    if(!drives.length)setText('usbDriveInfo','Conecte um pendrive e atualize a lista.')
  }
  catch(error){
    setText('usbDriveInfo','Não foi possível consultar as unidades USB.')
  }
  finally{
    button.disabled=!!window._usbStatus?.busy
  }
}
function updateDriveInfo(){
  const drive=selectedDrive();
  setText('usbDriveInfo',drive?drive.name+' · '+drive.fs+' · '+drive.free_gb+' GB livres de '+drive.total_gb+' GB':'Nenhuma unidade selecionada');
  updateUsbButtons()
}
function renderDownloadStatus(status, percent) {
  const panel = $('isoDownloadStatus');
  panel.hidden = status.operation !== 'download';
  if (panel.hidden) return;

  const choice = Array.from(document.querySelectorAll('[data-catalog-id]'))
    .find(button => button.dataset.catalogId === status.catalog_id);
  const name = choice?.querySelector('strong').textContent ||
    (status.catalog_id?.startsWith('tool-') ? 'ferramenta da Microsoft' : 'ISO');
  $('downloadMediaTool').hidden = !((status.error || status.result?.cancelled) &&
    ['windows10', 'windows11'].includes(status.catalog_id));
  const track = $('isoTrack');
  const cancel = $('cancelDownload');
  if (!status.busy) cancelRequested = false;
  const preparing = status.busy && !status.receiving;
  const unknownSize = status.busy && status.receiving && status.indeterminate;
  let title = 'Baixando ' + name;
  if (cancelRequested) title = 'Cancelando download';
  else if (preparing) title = 'Preparando download de ' + name;
  else if (status.error) title = 'Falha ao baixar ' + name;
  else if (status.result?.cancelled) title = 'Download cancelado';
  else if (status.result?.ok) title = name + ' · download concluído';
  if ($('isoDownloadTitle').textContent !== title) setText('isoDownloadTitle', title);

  track.hidden = !status.busy && !status.result?.ok;
  setText('isoDownloadPercent', track.hidden ? '' : unknownSize ? 'Total desconhecido' : percent + '%');
  if (unknownSize) track.removeAttribute('value');
  else track.value = percent;
  setText('isoDownloadMessage', status.result?.ok && status.result.path
    ? 'Arquivo salvo em ' + status.result.path
    : status.error || status.message);
  cancel.hidden = !status.busy;
  cancel.disabled = cancelRequested;
}

async function pollUsbStatus() {
  if (readingUsbStatus) return;
  readingUsbStatus = true;
  try {
    const status = await window.pywebview.api.get_usb_status();
    window._usbStatus = status;
    const rawPercent = clamp((Number(status.percent) || 0) * 100);
    const percent = status.operation === 'download' ? Math.floor(rawPercent) : Math.round(rawPercent);
    $('usbProgressBar').style.width = percent + '%';
    setText('usbPercent', status.indeterminate && status.busy ? '…' : percent + '%');
    setText('usbStatusMessage', status.message || 'Pronto para criar sua mídia de instalação.');
    $('usbStatusMessage').classList.toggle('usb-status-error', !!status.error);
    $('usbStatusMessage').classList.toggle('usb-status-success', !!status.result?.ok && !status.busy);
    renderDownloadStatus(status, percent);

    const newlyFinished = status.task_id != null ? status.task_id !== lastFinishedUsbTask : usbWasBusy;
    if (!status.busy && newlyFinished && (status.error || status.result)) {
      lastFinishedUsbTask = status.task_id;
      if (status.error) toast(status.error, 'error');
      else if (status.result.ok) {
        toast(status.result.message || 'Operação concluída.');
        if (status.operation === 'download' && status.result.family !== 'linux' && status.result.path) {
          $('isoPath').value = status.result.path;
          if (status.catalog_id) $('isoSha256').value = status.result.sha256 || '';
          if (['10', '11'].includes(status.result.version)) $('usbWinVersion').value = status.result.version;
        }
        if (['format', 'create'].includes(status.operation)) void refreshUsbDrives();
      }
    }
    usbWasBusy = !!status.busy;
    updateUsbButtons();
  } catch (error) {
    /* A próxima consulta recupera o estado se a janela estiver indisponível. */
  } finally {
    readingUsbStatus = false;
  }
}
async function chooseIso(){
  try{
    const path=await window.pywebview.api.select_usb_iso();
    if(path){
      if ($('isoPath').value !== path) $('isoSha256').value = '';
      $('isoPath').value=path;
      updateUsbButtons()
    }
  }
  catch(error){
    toast('Não foi possível selecionar a ISO.','error')
  }
}
function showDriverFolder(kind,info){
  const isNetwork = kind === 'network';
  const pathId = isNetwork ? 'networkDriverPath' : 'videoDriverPath';
  const infoId = isNetwork ? 'networkDriverInfo' : 'videoDriverInfo';
  window[isNetwork ? '_usbNetworkDrivers' : '_usbVideoDrivers'] = info || null;
  $(pathId).value = info?.path || '';
  const emptyMessage = isNetwork
    ? 'Selecione a pasta extraída do driver do Wi-Fi ou da placa-mãe.'
    : 'Selecione o pacote AMD ou NVIDIA extraído, contendo arquivos .INF.';
  const message = info
    ? `${info.inf_count} arquivos .INF · ${info.file_count} arquivos · ${formatBytes(info.size_bytes)}`
    : emptyMessage;
  setText(infoId, message);
  updateUsbButtons()
}
async function chooseDriverFolder(kind){
  try{
    const info=await window.pywebview.api.select_usb_driver_folder();
    if(info)showDriverFolder(kind,info)
  }
  catch(error){
    toast(error?.message||'Não foi possível ler a pasta de drivers.','error')
  }
}
async function formatUsb() {
  const drive = selectedDrive();
  if (!drive) return;
  try {
    const result = await window.pywebview.api.format_usb_drive(drive.path, $('usbFilesystem').value);
    if (result.cancelled) toast(result.message || 'Formatação cancelada.');
    else if (!result.ok) toast(result.message, 'error');
    else toast('Formatação iniciada.');
  }
  catch (error) {
    toast('Não foi possível iniciar a formatação.', 'error');
  }
}
async function chooseDownload(startDownload) {
  if (choosingDownload || window._usbStatus?.busy) return;
  choosingDownload = true;
  updateUsbButtons();
  try {
    const result = await startDownload();
    if (!result || result.cancelled) return;
    if (!result.ok) {
      toast(result.message || 'Não foi possível iniciar o download.', 'error');
      return;
    }
    cancelRequested = false;
    await pollUsbStatus();
  } catch (error) {
    toast(error?.message || 'Não foi possível iniciar o download.', 'error');
  } finally {
    choosingDownload = false;
    updateUsbButtons();
  }
}
function downloadIso() {
  const url = $('isoUrl').value.trim();
  const expectedSha256 = $('isoSha256').value.trim();
  if (!url) {
    toast('Cole o link HTTPS direto da ISO da Microsoft.', 'error');
    return;
  }
  return chooseDownload(async () => {
    const path = await window.pywebview.api.choose_iso_save_path();
    if (!path) return null;
    return window.pywebview.api.download_usb_iso(url, path, expectedSha256);
  });
}
async function cancelDownload() {
  if (cancelRequested) return;
  cancelRequested = true;
  $('cancelDownload').disabled = true;
  setText('isoDownloadTitle', 'Cancelando download');
  try {
    const result = await window.pywebview.api.cancel_usb_download();
    if (!result.ok) cancelRequested = false;
  } catch (error) {
    cancelRequested = false;
    toast('Não foi possível solicitar o cancelamento.', 'error');
  }
  await pollUsbStatus();
}
async function runUsbTask(method, description) {
  const result = await method();
  if (result && !result.ok) {
    toast(result.message || 'Não foi possível iniciar a operação.', result.cancelled ? 'success' : 'error');
    return;
  }
  if (result) toast(description);
  await pollUsbStatus();
}
async function createUsb() {
  const drive = selectedDrive();
  const options = usbOptions();
  if (!drive || !$('isoPath').value) return;
  await runUsbTask(
  () => window.pywebview.api.create_usb_media($('isoPath').value, drive.path, options),
  'Criação da mídia iniciada.'
  );
}
async function injectUsb() {
  const drive = selectedDrive();
  if (!drive) return;
  await runUsbTask(
  () => window.pywebview.api.inject_usb_unattend(drive.path, usbOptions()),
  'Gravação da configuração iniciada.'
  );
}
async function previewXml() {
  try{
    $('xmlPreviewContent').textContent=await window.pywebview.api.preview_usb_unattend(usbOptions());
    $('xmlDialog').showModal()
  }
  catch(error){
    toast('Não foi possível gerar a pré-visualização.','error')
  }
}
async function saveXml() {
  try {
    const path = await window.pywebview.api.choose_unattend_save_path();
    if (!path) return;
    const result = await window.pywebview.api.save_usb_unattend(usbOptions(), path);
    toast(result.message, result.ok || result.cancelled ? 'success' : 'error');
  }
  catch (error) {
    toast('Não foi possível salvar o XML.', 'error');
  }
}
function applyUsbPreset(preset){
  const defaultOptions = new Set([
    'bypass_requirements',
    'bypass_ms_account',
    'bypass_nro',
    'prevent_bitlocker',
    'disable_telemetry',
    'disable_tips',
    'dark_mode',
    'taskbar_left',
    'show_file_extensions',
  ]);
  const schemaOptions = (usbSchema?.groups || []).flatMap(group => group.items);

  document.querySelectorAll('[data-usb-option]').forEach(box => {
    if (preset === 'clear') {
      box.checked = false;
    } else if (preset === 'gamer') {
      box.checked = Boolean(schemaOptions.find(item => item.key === box.dataset.usbOption)?.default);
    } else {
      box.checked = defaultOptions.has(box.dataset.usbOption);
    }
  });
}
function applyWingetPreset(preset){
  const groups = usbSchema?.apps || [];

  document.querySelectorAll('[data-winget-id]').forEach(box => {
    const group = groups.find(item => item.items.some(app => app[1] === box.dataset.wingetId));
    const app = group?.items.find(item => item[1] === box.dataset.wingetId);
    const category = group?.category || '';
    const isGamerCategory = ['gamer', 'jogos', 'Runtimes'].some(value => category.includes(value));
    const isProductivityCategory = ['Utilitários', 'Navegadores', 'Comunicação'].some(value => category.includes(value));
    const selectedByPreset = (preset === 'gamer' && isGamerCategory)
      || (preset === 'productivity' && isProductivityCategory);
    box.checked = preset === 'all' || selectedByPreset || (preset !== 'none' && Boolean(app?.[2]));
  });
}
function startNavigation(){
  document.querySelectorAll('a[href^="#"]').forEach(link=>link.addEventListener('click',event=>{
    const target=$(link.getAttribute('href').slice(1));if(target){
      event.preventDefault();target.scrollIntoView({
        behavior:'smooth',block:'start'
      }
      )
    }
  }
  ));
  const railLinks=[...document.querySelectorAll('.rail-link')];
  if('IntersectionObserver'in window){
    const observer=new IntersectionObserver(entries=>entries.forEach(entry=>{
      if(entry.isIntersecting){
        railLinks.forEach(link=>link.classList.toggle('active',link.getAttribute('href')==='#'+entry.target.id))
      }
    }
    ),{
      root:$('pageContent'),rootMargin:'-12% 0px -72% 0px',threshold:0
    }
    );
    railLinks.forEach(link=>{
      const target=$(link.getAttribute('href').slice(1));if(target)observer.observe(target)
    }
    )
  }
}
function applyZoom(value) {
  uiZoom = Math.max(0.9, Math.min(1.2, Math.round(value * 10) / 10));
  document.documentElement.style.zoom = uiZoom;
  try {
    localStorage.setItem('ccb-ui-zoom', String(uiZoom));
  }
  catch (error) {
    /* preferência opcional */ 
  }
}
function setLightweightMode(enabled) {
  const button = $('lightModeToggle');
  document.body.classList.toggle('lightweight', enabled);
  button.setAttribute('aria-pressed', String(enabled));
  button.textContent = enabled ? 'Modo completo' : 'Modo leve';
  try {
    localStorage.setItem('ccb-lightweight-mode', enabled ? '1' : '0');
  }
  catch (error) {
    /* preferência opcional */ 
  }
}
function startPolling() {
  if (document.hidden || !window.pywebview?.api) return;
  if (!snapshotTimer) snapshotTimer = setInterval(poll, 1000);
  if (!usbStatusTimer) usbStatusTimer = setInterval(pollUsbStatus, 850);
  poll();
  pollUsbStatus();
}
function stopPolling() {
  clearInterval(snapshotTimer);
  clearInterval(usbStatusTimer);
  snapshotTimer = null;
  usbStatusTimer = null;
}
function showGpuTuning(state) {
  setText('gpuTarget', state.name || 'Driver NVIDIA compatível indisponível.');
  $('clockControls').disabled = !state.max_clock;
  $('clockTarget').max = state.max_clock || 0;
  $('clockDial').max = state.max_clock || 1;
  if (!$('clockTarget').value && state.max_clock && lastSnapshot?.gpu?.gpu_clock_mhz > 0) {
    $('clockTarget').value = Math.min(state.max_clock, lastSnapshot.gpu.gpu_clock_mhz);
  }
  $('clockDial').value = $('clockTarget').value || 1;
  $('clockTarget').placeholder = state.max_clock ? 'Até ' + state.max_clock : 'N/D';
  for (const domain of ['core', 'memory']) {
    const info = state.offsets?.[domain];
    $(domain + 'OffsetGroup').disabled = !info;
    if (!info) continue;
    const input = $(domain + 'Offset');
    input.min = info.minimum;
    input.max = info.maximum;
    if (input.dataset.observed !== String(info.value)) {
      input.value = info.value;
      input.dataset.observed = String(info.value);
    }
    setText(domain + 'OffsetRead', info.value + ' MHz');
    input.title = 'Faixa do driver: ' + info.minimum + ' a ' + info.maximum + ' MHz';
  }
  $('curveControls').disabled = !state.fans;
  $('gpuRestore').disabled = !state.active;
  setText('gpuTuneStatus', state.message || '');
}
function init() {
  $('clockDial').oninput = () => { $('clockTarget').value = $('clockDial').value; };
  $('clockTarget').oninput = () => { $('clockDial').value = $('clockTarget').value; };
  function previewFan(event) {
    const low = $('fanLow'), high = $('fanHigh');
    if (+low.value > +high.value) {
      if (event.target === low) high.value = low.value;
      else low.value = high.value;
    }
    const y = percent => 128 - percent * 1.12;
    setText('lowPct', low.value + '%');
    setText('highPct', high.value + '%');
    $('lowPoint').setAttribute('cy', y(low.value));
    $('highPoint').setAttribute('cy', y(high.value));
    $('fanLine').setAttribute('points', '36,' + y(low.value) + ' 198.5,' + y(high.value) + ' 296,16');
  }
  $('fanLow').oninput = $('fanHigh').oninput = previewFan;
  const tuningAction = async (action) => {
    try { showGpuTuning(await action()); }
    catch { setText('gpuTuneStatus', 'Falha ao consultar o controle da GPU.'); }
  };
  for (const domain of ['core', 'memory']) {
    $(domain + 'OffsetApply').onclick = () => {
      const input = $(domain + 'Offset');
      if (input.value && input.reportValidity()) tuningAction(() => window.pywebview.api.apply_gpu_offset(domain, Number(input.value)));
    };
  }
  $('applyClock').onclick = () => tuningAction(() => window.pywebview.api.apply_gpu_clock(Number($('clockTarget').value)));
  $('applyCurve').onclick = () => tuningAction(() => window.pywebview.api.apply_gpu_curve(Number($('fanLow').value), Number($('fanHigh').value)));
  $('gpuRestore').onclick = () => tuningAction(() => window.pywebview.api.restore_gpu_controls());

  try {
    const savedZoom = Number(localStorage.getItem('ccb-ui-zoom'));
    if (savedZoom >= 0.9 && savedZoom <= 1.2) uiZoom = savedZoom;
  }
  catch (error) {
    /* preferência opcional */ 
  }
  applyZoom(uiZoom);
  try {
    setLightweightMode(localStorage.getItem('ccb-lightweight-mode') === '1');
  }
  catch (error) {
    setLightweightMode(false);
  }
  $('zoomOut').addEventListener('click', () => applyZoom(uiZoom - 0.1));
  $('zoomIn').addEventListener('click', () => applyZoom(uiZoom + 0.1));
  $('lightModeToggle').addEventListener('click', () => setLightweightMode(!document.body.classList.contains('lightweight')));
  $('restoreProfile').addEventListener('click', () => applyProfile({
    dataset: {
      profile: 'balanced' 
    }
  }
  ));
  updateClock();
  setInterval(updateClock, 1000);
  document.querySelectorAll('.profile-option').forEach(button => button.addEventListener('click', () => applyProfile(button)));
  $('cleanMemory').addEventListener('click', cleanMemory);
  $('scanDisk').addEventListener('click', scanDisk);
  $('cleanDisk').addEventListener('click', cleanDisk);
  $('selectAllDisk').addEventListener('click', () => {
    document.querySelectorAll('[data-disk]').forEach(box => {
      box.checked = true; 
    }
    );
    updateDiskSelection();
  }
  );
  $('emptyRecycle').addEventListener('change', updateDiskSelection);
  $('powerSlider').addEventListener('input', event => {
    powerSliderDirty = true;
    setText('powerValue', Math.round(event.target.value) + ' W');
  }
  );
  $('applyPower').addEventListener('click', async () => {
    const button = $('applyPower');
    button.disabled = true;
    try {
      const result = await window.pywebview.api.set_gpu_power_limit(Number($('powerSlider').value));
      toast(result.message, result.ok ? 'success' : 'error');
      if (result.ok) {
        $('powerSlider').value = result.watts || $('powerSlider').value;
        setText('powerValue', Math.round($('powerSlider').value) + ' W');
        powerSliderDirty = true;
        await poll();
      }
    }
    catch (error) {
      toast('Não foi possível aplicar o limite da GPU.', 'error');
    }
    finally {
      button.disabled = $('powerSlider').disabled;
    }
  }
  );
  $('refreshUsb').addEventListener('click', refreshUsbDrives);
  $('usbDrive').addEventListener('change', updateDriveInfo);
  $('browseIso').addEventListener('click', chooseIso);
  $('selectNetworkDrivers').addEventListener('click', () => chooseDriverFolder('network'));
  $('selectVideoDrivers').addEventListener('click', () => chooseDriverFolder('video'));
  $('clearNetworkDrivers').addEventListener('click', () => showDriverFolder('network', null));
  $('clearVideoDrivers').addEventListener('click', () => showDriverFolder('video', null));
  $('formatUsb').addEventListener('click', formatUsb);
  document.querySelectorAll('[data-catalog-id]').forEach(button => {
    button.addEventListener('click', () =>
      chooseDownload(() => window.pywebview.api.download_catalog_iso(button.dataset.catalogId))
    );
  });
  $('downloadIso').addEventListener('click', downloadIso);
  $('cancelDownload').addEventListener('click', cancelDownload);
  $('downloadMediaTool').addEventListener('click', () =>
    chooseDownload(() => window.pywebview.api.download_windows_media_tool(window._usbStatus.catalog_id))
  );
  $('createUsb').addEventListener('click', createUsb);
  $('injectUsb').addEventListener('click', injectUsb);
  $('previewXml').addEventListener('click', previewXml);
  $('saveXml').addEventListener('click', saveXml);
  $('closeXml').addEventListener('click', () => $('xmlDialog').close());
  document.querySelectorAll('[data-usb-preset]').forEach(button => button.addEventListener('click', () => applyUsbPreset(button.dataset.usbPreset)));
  document.querySelectorAll('[data-winget-preset]').forEach(button => button.addEventListener('click', () => applyWingetPreset(button.dataset.wingetPreset)));
  document.addEventListener('click', event => {
    const link = event.target.closest('a[href^="https://"]');
    if (!link) return;
    event.preventDefault();
    window.pywebview.api.open_external_url(link.href).then(result => {
      if (!result.ok) toast(result.message, 'error');
    }
    ).catch(() => toast('Não foi possível abrir o link externo.', 'error'));
  }
  );
  document.addEventListener('visibilitychange', () => {
    document.body.classList.toggle('page-hidden', document.hidden);
    if (document.hidden) stopPolling();
    else startPolling();
  }
  );
  startNavigation();
  loadDiskTargets();
  loadUsbSchema();
  refreshUsbDrives();
  startPolling();
}
window.addEventListener('pywebviewready',init);
