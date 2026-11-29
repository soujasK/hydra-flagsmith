const view = document.querySelector('#view');
let stream;
let campaignPoll;
let planePoll;

function stopFeed() {
  stream?.close();
  stream = undefined;
  clearInterval(campaignPoll);
  clearInterval(planePoll);
}
let generation = 0;
let health = {};
const active = ['queued', 'running', 'cancelling'];
const notice = 'INJECTED FAULT — NOT AN UPSTREAM FLAGSMITH BUG';

function element(tag, text, attributes = {}) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body),
  };
  const response = await fetch('/api/' + path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

function pretty(data) {
  return element('pre', JSON.stringify(data, null, 2));
}

function link(text, href, className) {
  return element('a', text, className ? {href, class: className} : {href});
}

function feedback() {
  return element('p', '', {id: 'feedback', role: 'status'});
}

function pageHeading(title, description, back) {
  const intro = element('div', undefined, {class:'page-heading'});
  if (back) intro.append(back);
  intro.append(element('h1', title), element('p', description));
  return intro;
}

function action(text, callback, localStatus) {
  const button = element('button', text, {type:'button'});
  button.onclick = async () => {
    button.disabled = true;
    const status = localStatus ?? document.querySelector('#feedback');
    if (status) status.textContent = 'Working…';
    try { await callback(status); }
    catch (error) { if (status) status.textContent = error.message; }
    finally { button.disabled = false; }
  };
  return button;
}

function downloadJSON(filename, payload) {
  downloadFile(filename, JSON.stringify(payload, null, 2), 'application/json');
}

function downloadFile(filename, contents, type) {
  const object = URL.createObjectURL(new Blob([contents], {type}));
  element('a', undefined, {href:object, download:filename}).click();
  setTimeout(() => URL.revokeObjectURL(object), 1000);
}

function field(form, title, type, value) {
  const label = element('label', title);
  const input = element('input', undefined, {type, value});
  label.append(input);
  form.append(label);
  return input;
}

const coverageReasons = {
  requested_count_met: 'Requested count met',
  finite_scenario_space_exhausted: 'Generator exhausted all distinct scenarios in this family',
  candidate_attempt_limit_reached: 'Candidate attempt limit reached before the requested count',
  candidate_stream_exhausted: 'Candidate generator ran out before the requested count',
  campaign_time_limit_reached: 'Campaign time limit reached',
  cancel_requested: 'Cancelled by request',
  workbench_restarted: 'Workbench restarted during execution',
  campaign_execution_error: 'Campaign execution failed',
  legacy_accounting_unavailable: 'Historical run · generator accounting unavailable',
};

function coverageSummary(run) {
  const coverage = run.coverage;
  const state = active.includes(run.state) ? run.state : coverage.state.replaceAll('_', ' ');
  const reason = coverageReasons[coverage.reason] ?? coverage.reason?.replaceAll('_', ' ');
  return state + ' · ' + coverage.evaluated + ' / ' + coverage.requested + ' evaluated'
    + (reason ? ' · ' + reason : '');
}

function runLabel(run) {
  if (run.settings.source === 'sandbox-regression') return 'Captured checkout';
  const strategy = run.settings.strategy && run.settings.strategy !== 'uniform' || run.settings.variant
    ? ' · ' + run.settings.strategy + (run.settings.variant ? ' (Flagsmith variant ' + run.settings.variant + ')' : '') : '';
  return 'Seed ' + run.settings.seed + strategy;
}

function dataTable(headings, rows, label) {
  const shell = element('div', undefined, {class:'evidence-table', tabindex:'0'});
  const table = element('table', undefined, {'aria-label':label});
  const header = table.createTHead().insertRow();
  for (const heading of headings) header.append(element('th', heading, {scope:'col'}));
  const body = table.createTBody();
  for (const values of rows) {
    const row = body.insertRow();
    for (const value of values) row.append(element('td', String(value)));
  }
  shell.append(table);
  return shell;
}

function renderSemantic(target, evidence) {
  target.replaceChildren(element('p', evidence.scope + ' The table describes observed input shapes.'));
  target.append(dataTable(['Pattern', 'Spec relationship', 'Campaign evidence'], evidence.catalog.map(item => [
    item.description, item.basis === 'known_spec_pattern' ? 'Known spec pattern' : 'Generated combination',
    item.evaluations ? item.evaluations + ' evaluated' : 'Unexplored in this run',
  ]), 'Semantic catalog'));
  const list = element('details');
  list.append(element('summary', 'Observed combinations'),
    dataTable(['Pattern', 'Trait types', 'Operators', 'Conditions', 'Nesting', 'Segments', 'Override category', 'Priorities', 'Cases'],
      evidence.combinations.map(c => [c.pattern, c.trait_types.join(', ') || 'None', c.operators.join(', ') || 'None',
        c.conditions, c.logical_depth, c.matching_segments_inferred == null ? c.segments + ' configured'
          : c.matching_segments_inferred + ' inferred matches', c.override_type,
        c.priorities.join(', ') || 'None', c.evaluations]), 'Observed combinations'),
    pretty(evidence.combinations));
  target.append(list);
  const scope = element('details');
  scope.append(element('summary', 'Unsupported campaign dimensions'));
  for (const description of Object.values(evidence.unsupported)) scope.append(element('p', description));
  target.append(scope);
}

function releaseComparison(report) {
  const figure = element('figure', undefined, {class:'observation-plot', 'aria-label':'Release observations'});
  const caption = element('figcaption');
  const tabs = element('div', undefined, {class:'attempt-tabs', role:'group', 'aria-label':'Recorded attempts'});
  caption.append(element('span', 'Observed outputs'), tabs);
  const graph = element('div', undefined, {class:'observation-graph'});
  const drawing = element('canvas', undefined, {width:400, height:320, 'aria-hidden':'true'});
  const lanes = element('div', undefined, {class:'observation-lanes', 'aria-live':'polite'});
  graph.append(drawing, lanes);
  const source = element('div', undefined, {class:'plot-source'});
  figure.append(caption, graph, source);
  const attempts = report.attempts ?? {baseline:[report.baseline], candidate:[report.candidate]};
  const count = Math.min(attempts.baseline.length, attempts.candidate.length);
  function inspect(index) {
    [...tabs.children].forEach((button, i) => button.setAttribute('aria-pressed', String(index === i)));
    lanes.replaceChildren();
    const baseline = attempts.baseline[index], candidate = attempts.candidate[index];
    const shared = baseline.snapshot && baseline.snapshot === candidate.snapshot;
    const equal = shared && baseline.output && candidate.output
      && ['enabled','found','value','valuePresent','variant'].every(
        field => JSON.stringify(baseline.output[field]) === JSON.stringify(candidate.output[field]));
    lanes.classList.toggle('converged', Boolean(equal));
    source.textContent = shared ? 'Shared snapshot  /  ' + baseline.snapshot.slice(0, 14) : 'Snapshot identity unconfirmed';
    const ctx = drawing.getContext('2d');
    ctx.clearRect(0, 0, drawing.width, drawing.height);
    for (const [i, row] of [baseline, candidate].entries()) {
      const unavailable = !row.output;
      const stop = row.status === 'EXECUTION_FAILURE';
      const value = row.reason === 'BIGINT_SERIALIZATION' ? 'BigInt error'
        : row.output ? JSON.stringify(row.output.value) : row.reason ?? row.status;
      const lane = element('div', undefined, {class:'plot-lane' + (stop ? ' stopped' : '')});
      lane.append(element('span', (i ? 'Candidate' : 'Baseline') + '  /  ' + (row.version ?? 'Unknown release')),
        element('strong', value), element('small', unavailable ? row.status.replaceAll('_',' ').toLowerCase()
          : row.output.enabled ? 'Flag enabled' : 'Flag disabled'));
      if (equal && !i) lane.firstChild.textContent = 'Both releases  /  ' + baseline.version + ' + ' + candidate.version;
      if (!equal || !i) lanes.append(lane);
      const laneY = i ? 234 : 86;
      const endY = equal ? 160 : laneY;
      const startY = shared && !equal ? 160 : laneY;
      ctx.strokeStyle = stop ? '#f3a281' : '#d0e1bc';
      ctx.lineWidth = 4; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(30, startY); ctx.lineTo(77, startY);
      ctx.bezierCurveTo(171, startY, 183, endY, 278, endY); ctx.lineTo(354, endY); ctx.stroke();
      ctx.fillStyle = '#26372f'; ctx.beginPath(); ctx.arc(30, startY, 9, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.beginPath();
      if (stop) {
        ctx.moveTo(354, endY - 8); ctx.lineTo(370, endY + 8);
        ctx.moveTo(354, endY + 8); ctx.lineTo(370, endY - 8);
      } else ctx.arc(363, endY, 8, 0, Math.PI * 2);
      ctx.stroke();
    }
  }
  for (let i = 0; i < count; i++) {
    const button = element('button', 'Attempt ' + (i + 1), {type:'button'});
    button.onclick = () => inspect(i);
    tabs.append(button);
  }
  if (count) inspect(0);
  return figure;
}

function reductionTrace(reduction, originalReport, options = {}) {
  const section = element('section', undefined, {class:'reduction-figure', 'aria-label':'Interactive reduction trace'});
  const chart = element('div', undefined, {class:'size-chart'});
  const header = element('div', undefined, {class:'chart-heading'});
  const saved = reduction.before.canonical_bytes - reduction.after.canonical_bytes;
  header.append(element('h3', 'Input size by replay step'), element('span', saved.toLocaleString() + ' bytes removed'));
  const chooser = element('div', undefined, {class:'size-columns', role:'group', 'aria-label':'Inspect a reduction stage'});
  const detail = element('div', undefined, {class:'step-note', 'aria-live':'polite'});
  const states = [{label:'Generated input', metrics:reduction.before, report:originalReport}];
  for (const step of reduction.history) {
    const key = step.path.at(-2);
    const label = {traits:'Trait', segments:'Segment', feature_states:'Flag',
      multivariate_feature_state_values:'Variant'}[key] ?? String(key);
    states.push({label, metrics:step.after, report:step.report, step});
  }
  const maximum = Math.max(...states.map(state => state.metrics.canonical_bytes));
  chooser.style.gridTemplateColumns = 'repeat(' + states.length + ', minmax(0, 1fr))';
  function select(index) {
    const {label, metrics, report, step} = states[index];
    [...chooser.children].forEach((button, i) => button.setAttribute('aria-pressed', String(index === i)));
    const location = step ? step.path.join(' / ') : 'Original generated configuration';
    const edit = step ? (step.accepted ? 'Removal retained' : 'Removal rejected') : 'Before reduction';
    const delta = step ? step.before.canonical_bytes - metrics.canonical_bytes : 0;
    const removedName = step?.removed?.multivariate_feature_option?.value
      ?? step?.removed?.feature?.name ?? step?.removed?.name;
    const values = element('dl', undefined, {class:'step-results'});
    for (const sdk of [report.baseline, report.candidate]) {
      values.append(element('dt', 'Node ' + (sdk?.version ?? 'unknown')), element('dd',
        sdk?.output ? JSON.stringify(sdk.output.value) : sdk?.reason ?? sdk?.status ?? 'Unavailable'));
    }
    detail.replaceChildren(element('p', edit, {class:'step-decision'}),
      element('h4', removedName ? 'Remove “' + removedName + '”' : step ? label + ' removal' : label),
      element('p', metrics.canonical_bytes.toLocaleString() + ' bytes' + (step ? '  /  ' + delta.toLocaleString() + ' fewer' : ''), {class:'step-bytes'}),
      element('code', location), values);
    if (step) {
      const removed = element('details');
      removed.append(element('summary', 'Inspect removed value'), pretty(step.removed));
      detail.append(removed);
    }
    options.onSelect?.(index);
  }
  for (const [index, state] of states.entries()) {
    const bytes = state.metrics.canonical_bytes;
    const button = element('button', undefined, {type:'button','aria-label':'Inspect ' + state.label + ', ' + bytes + ' bytes'});
    const track = element('span', undefined, {class:'size-track','aria-hidden':'true'});
    const bar = element('span', undefined, {class:'size-bar'});
    bar.style.height = (bytes / maximum * 100) + '%';
    if (state.step) {
      const prior = element('span', undefined, {class:'size-prior'});
      prior.style.height = (state.step.before.canonical_bytes / maximum * 100) + '%';
      track.append(prior);
    }
    track.append(bar);
    button.append(element('span', bytes.toLocaleString(), {class:'size-label'}), track,
      element('span', index ? state.label : 'Input', {class:'size-kind'}));
    button.onclick = () => select(index);
    button.onkeydown = event => {
      const target = {ArrowRight:Math.min(index + 1, states.length - 1),
        ArrowLeft:Math.max(index - 1, 0), Home:0, End:states.length - 1}[event.key];
      if (target === undefined) return;
      event.preventDefault();
      chooser.children[target].focus();
      select(target);
    };
    chooser.append(button);
  }
  chart.append(header, chooser, element('small', 'Canonical JSON bytes. Outline marks size before each attempted removal.'));
  section.append(chart, detail);
  select(Number.isInteger(options.startIndex) && options.startIndex >= 0 && options.startIndex < states.length
    ? options.startIndex : states.reduce((latest, state, index) => state.step?.accepted ? index : latest, 0));
  return section;
}

async function notebookView(token, requestedStep) {
  const top = element('div', undefined, {class:'notebook-heading'});
  const source = element('p', 'Loading investigation…', {class:'notebook-source'});
  top.append(source, element('h1','Reduction notebook'));
  const controls = element('div', undefined, {class:'notebook-actions'});
  const status = feedback();
  const body = element('div');
  let revision = 0;
  function show(campaign, saved) {
    const r = campaign.reduction;
    source.textContent = (saved ? 'Saved investigation' : 'Fresh local investigation') + '  /  Seed ' + campaign.seed;
    body.replaceChildren();
    if (!r?.verified || !campaign.selected) {
      body.append(element('p', 'No reduced case passed the historical replay.'));
      return;
    }
    const caption = element('p', undefined, {class:'notebook-caption'});
    const retained = r.history.filter(step => step.accepted).length;
    caption.textContent = retained + ' edits reduced the generated identity-override case from '
      + r.before.canonical_bytes.toLocaleString() + ' to ' + r.after.canonical_bytes.toLocaleString()
      + ' bytes. Select an edit to inspect the field and its replay.';
    const trace = reductionTrace(r, campaign.selected.report, {
      startIndex: requestedStep === undefined ? undefined : Number(requestedStep),
      onSelect: index => {
        requestedStep = String(index);
        history.replaceState(null, '', saved ? '#notebook/' + index : '#notebook');
      }
    });
    const files = element('div', undefined, {class:'notebook-files'});
    files.append(action('Download minimized witness', async message => {
      downloadJSON('hydra-node-generated-273.json',r.fixture);
      message.textContent = 'Minimized witness downloaded.';
    },status));
    if (saved) files.append(action('Copy step link', async message => {
      await navigator.clipboard.writeText(location.href);
      message.textContent = 'Link to this saved step copied.';
    },status));
    else files.append(action('Download investigation evidence', async message => {
      downloadJSON('hydra-historical-investigation.json',campaign);
      message.textContent = 'Fresh investigation evidence downloaded.';
    },status));
    const earlier = element('details', undefined, {class:'notebook-context'});
    earlier.append(element('summary', 'View original and minimized structures'),
      dataTable(['Structure','Original','Minimized'], Object.keys(r.before).map(k=>[k.replaceAll('_',' '),r.before[k],r.after[k]]),'Input structure comparison'));
    body.append(caption,trace,files,earlier);
  }
  const rerun = action('Rerun investigation', async message => {
    revision++;
    message.textContent = 'Generating cases and replaying the reduction…';
    const {report} = await api('discover-node', {});
    if (token !== generation) return;
    show(report,false);
    message.textContent = 'Investigation finished.';
  },status);
  controls.append(rerun);
  top.append(controls);
  view.append(top,body,status);
  try {
    const record = await api('recorded-reduction');
    if (token === generation && !revision) show(record,true);
  } catch (error) {
    if (token === generation && !revision) source.textContent = error.message;
  }
}

async function upgradeView(token, caseId) {
  const breadcrumb = element('div', undefined, {class:'investigation-path'});
  breadcrumb.append(link('Experiment Bench', '#bench'), element('span',' /  SDK upgrades'));
  const status = feedback();
  const proof = element('section', undefined, {class:'case-sheet', 'aria-label':'Upgrade evidence'});
  const evidence = element('section', undefined, {class:'report-evidence', 'aria-label':'Inspection tools'});
  const form = element('form', undefined, {class:'comparison-controls','aria-label':'Configure upgrade comparison'});
  form.onsubmit = event => event.preventDefault();
  const releases = {'8.1.0':'8.1.0', '8.1.1':'8.1.1', current:health.versions?.node ? health.versions.node + ' · installed' : 'Current install'};
  const fixtures = {curated:'Curated upstream example', generated:'Generated minimized witness'};
  if (caseId) fixtures.captured = 'Captured checkout case';
  function select(target, title, options, selected) {
    const label = element('label', title);
    const input = element('select');
    for (const [value, name] of Object.entries(options)) input.append(element('option', name, {value}));
    input.value = selected;
    label.append(input);
    target.append(label);
    return input;
  }
  const fixture = select(form, 'Configuration fixture', fixtures, caseId ? 'captured' : 'curated');
  const baseline = select(form, 'Baseline SDK', releases, caseId ? '8.1.1' : '8.1.0');
  const candidate = select(form, 'Candidate SDK', releases, caseId ? 'current' : '8.1.1');
  let revision = 0;
  function reset(text) {
    proof.replaceChildren(element('h1', 'Compare Node releases'), element('p', text));
    evidence.replaceChildren();
  }
  form.onchange = () => {
    revision++;
    reset('Run the selected pair to see how each release evaluates the fixture.');
    status.textContent = '';
  };
  function present(report, saved, fixtureName) {
    const body = element('div', undefined, {class:'case-narrative'});
    const title = report.classification === 'DOCUMENTED_FIX' ? 'Identity override regression'
      : report.classification === 'UNCHANGED' ? 'Matching flag outputs' : 'Release comparison';
    body.append(element('p', saved ? 'Saved investigation' : 'Fresh local comparison', {class:'report-origin'}),
      element('h1', title));
    const description = report.checkout && report.classification === 'UNCHANGED'
      ? 'Both Node releases returned ' + JSON.stringify(report.candidate.output.value) +
        ' for this checkout case. Both matched the provisioned expectation on two attempts.'
      : report.classification === 'DOCUMENTED_FIX'
      ? 'The baseline stopped while evaluating a multivariate flag. The candidate returned a value allowed by the reviewed contract.'
      : report.reason.replaceAll('_', ' ') + '.';
    body.append(element('p', description, {class:'report-intro'}));
    if (report.request) {
      const fields = element('dl', undefined, {class:'case-facts'});
      for (const [name, value] of [['Flag',report.request.feature], ['Identity',report.request.identity]]) {
        fields.append(element('dt',name), element('dd',value));
      }
      body.append(fields);
    }
    if (report.historical_issue) body.append(link('Flagsmith issue #273 ↗', report.historical_issue));
    if (report.checkout) body.append(link('Return to the captured checkout case', '#case/' + caseId));
    proof.replaceChildren(body);
    evidence.replaceChildren();
    if (!report.baseline || !report.candidate) return;
    proof.append(releaseComparison(report));
    const detail = element('details');
    detail.append(element('summary', 'Inspect comparison evidence'),
      element('h2', report.classification === 'DOCUMENTED_FIX' ? 'Documented fix reproduced' : 'Upgrade outcome'),
      element('p', fixtureName + ' · ' + report.reason.replaceAll('_',' ')),
      dataTable(['Evidence', 'Baseline ' + report.baseline.version, 'Candidate ' + report.candidate.version], [
        ['Worker status', report.baseline.status, report.candidate.status],
        ['Typed output or error', report.baseline.output ? JSON.stringify(report.baseline.output.value) : report.baseline.reason,
          report.candidate.output ? JSON.stringify(report.candidate.output.value) : report.candidate.reason],
        ['Enabled', report.baseline.output?.enabled ?? 'Unavailable', report.candidate.output?.enabled ?? 'Unavailable'],
        ['Reviewed expectation', report.baseline_contract ?? 'Not checked', report.candidate_contract ?? 'Not checked'],
      ], 'Node upgrade comparison'));
    if (report.reviewed) detail.append(element('p', 'Expected enabled value among ' + report.reviewed.allowed_values.join(', ')),
      link('Upstream regression test and fix', report.reviewed.basis));
    if (report.checkout) detail.append(element('p', report.checkout.basis),
      dataTable(['Document','SHA-256'], [
        ['Original self-hosted capture', report.checkout.capture_snapshot],
        ['Portable document evaluated here', report.snapshot],
      ], 'Checkout document provenance'));
    const raw = element('details');
    raw.append(element('summary', 'Full evidence and repeat attempts'), pretty(report));
    detail.append(raw);
    evidence.append(detail, action('Download comparison JSON', async message => {
      downloadJSON('hydra-node-upgrade.json', report);
      message.textContent = (saved ? 'Saved investigation' : report.classification + ' · exit ' + report.exit_code)
        + ' · evidence downloaded';
    }, status));
  }
  const compareButton = action('Compare selected releases', async message => {
    const request = ++revision;
    const selected = fixture.value;
    reset('Replaying the same fixture in isolated SDK processes.');
    message.textContent = 'Evaluating selected releases…';
    try {
      const selection = {fixture:selected, baseline:baseline.value, candidate:candidate.value};
      if (selected === 'captured') selection.case_id = caseId;
      const {report, exit_code} = await api('upgrade-node', selection);
      if (token !== generation || request !== revision) return;
      present(report, false, fixtures[selected]);
      message.textContent = report.classification + ' · exit ' + exit_code;
    } catch (error) {
      if (token !== generation || request !== revision) return;
      reset('This comparison could not finish.');
      message.textContent = error.message;
    }
  }, status);
  form.append(compareButton);
  reset('Loading the recorded comparison…');
  view.append(breadcrumb, proof, form, status, evidence, historicalDiscovery(token));
  if (caseId) {
    reset('Compare two installed Node releases on the portable configuration from this checkout case.');
    return;
  }
  try {
    const report = await api('recorded-upgrade');
    if (token === generation && revision === 0) present(report, true, fixtures.curated);
  } catch (error) {
    if (token === generation && revision === 0) reset(error.message);
  }
}

function historicalDiscovery(token) {
  const section = element('section', undefined, {class:'upgrade-proof historical-proof', 'aria-labelledby':'historical-heading'});
  const status = element('p', '', {role:'status'});
  const evidence = element('div');
  const intro = element('div', undefined, {class:'historical-intro'});
  const inputIndex = element('section', undefined, {class:'input-index','aria-label':'Generated input index'});
  const choices = element('div', undefined, {class:'input-choices',role:'group','aria-label':'Select generated input'});
  const selection = element('div', undefined, {class:'input-detail','aria-live':'polite'});
  inputIndex.append(element('h3','Generated inputs'), choices, selection);
  let selectedIndex = 0;
  let evaluatedRows;
  function displayInputs(shapes) {
    choices.replaceChildren();
    function inspect(shape) {
      selectedIndex = shape.index;
      for (const button of choices.children) button.setAttribute('aria-pressed', String(button.value === String(shape.index)));
      const row = evaluatedRows?.find(item => item.fixture.provenance.index === shape.index);
      const priority = shape.priority === 'uuid' ? 'UUID priority' : 'Numeric priority';
      const identity = shape.identity_matches ? 'Matching identity' : 'Different identity';
      selection.replaceChildren(element('strong', priority + ' · ' + identity),
        element('span', 'Allocation ' + shape.weights.join(' / ') + '%'));
      if (row) {
        const outcome = sdk => sdk?.output ? JSON.stringify(sdk.output.value) : sdk?.reason ?? sdk?.status ?? 'Unavailable';
        selection.append(element('small', '8.1.0 · ' + outcome(row.report.baseline) + '   /   8.1.1 · ' + outcome(row.report.candidate)));
      } else selection.append(element('small', 'Awaiting SDK evaluation'));
    }
    for (const shape of shapes) {
      const num = String(shape.index + 1).padStart(2,'0');
      const button = element('button', num, {type:'button', value:shape.index,'aria-label':'Inspect generated input ' + num});
      button.onclick = () => inspect(shape);
      choices.append(button);
    }
    if (shapes.length) inspect(shapes.find(shape => shape.index === selectedIndex) ?? shapes[0]);
  }
  api('discovery-inputs').then(shapes => {
    if (token === generation && !evaluatedRows) displayInputs(shapes);
  }).catch(error => { if (!evaluatedRows) selection.textContent = error.message; });
  intro.append(element('h2', 'Historical rediscovery', {id:'historical-heading'}),
    element('p', 'Explore eight variations of the documented identity-override regression. Run seed 7 to find which inputs preserve the failure.'),
    action('Generate historical variants', async message => {
      evidence.replaceChildren();
      if (evaluatedRows) {
        const shapes = evaluatedRows.map(row => row.fixture.provenance);
        evaluatedRows = undefined;
        displayInputs(shapes);
      }
      message.textContent = 'Running generated inputs and reducing a matching witness…';
      const {report, exit_code} = await api('discover-node', {});
      if (token !== generation) return;
      message.textContent = '';
      evaluatedRows = report.cases;
      displayInputs(report.cases.map(row => row.fixture.provenance));
      const cases = dataTable(['Configuration', '8.1.0 outcome', '8.1.1 value', 'Historical evidence'],
        report.cases.map(row => {
          const shape = row.fixture.provenance;
          const {baseline, candidate} = row.report;
          const input = (shape.priority === 'uuid' ? 'UUID' : 'Numeric') + ' · ' +
            (shape.identity_matches ? 'Matching' : 'Different') + '\n' + shape.weights.join(' / ') + '%';
          const outcome = baseline?.reason === 'BIGINT_SERIALIZATION' ? 'BigInt serialization'
            : baseline?.reason ?? (baseline?.status === 'EVALUATED' ? 'Evaluated' : row.report.reason);
          let evidenceLabel = 'Historical match unverified';
          if (row.historical_signature) evidenceLabel = 'Verified reproduction';
          else if (!row.fixture.reviewed) evidenceLabel = 'No applicable expectation';
          else if (row.report.classification === 'UNCHANGED' && row.report.candidate_contract === 'PASS')
            evidenceLabel = 'Both releases satisfy expectation';
          return [input, outcome,
            candidate?.output ? JSON.stringify(candidate.output.value) : candidate?.reason ?? row.report.reason,
            evidenceLabel];
        }), 'Generated identity-override cases');
      cases.classList.add('historical-cases');
      const caseRows = cases.querySelectorAll('tbody tr');
      report.cases.forEach((row, i) => {
        if (row.historical_signature) caseRows[i].classList.add('historical-witness');
        if (row.report.baseline?.reason === 'BIGINT_SERIALIZATION') caseRows[i].cells[1].classList.add('signal');
      });
      evidence.append(element('p', report.matches + ' reviewed reproductions across ' + report.tested +
        ' generated cases · exit ' + exit_code, {class:'historical-summary'}), cases);
      if (report.cases.some(row => !row.fixture.reviewed && !row.fixture.provenance.identity_matches &&
          row.report.baseline?.reason === 'BIGINT_SERIALIZATION')) {
        evidence.append(element('p', 'The older SDK also raised BigInt errors for a different identity. The reviewed expectation covers a matching identity override, so those errors remain unattributed.'));
      }
      const reduction = report.reduction;
      if (!reduction?.verified) {
        evidence.append(element('p', 'No minimized witness passed a fresh historical replay.'));
        return;
      }
      evidence.append(element('h3', 'Minimized witness replayed'),
        element('p', 'Node 8.1.0 repeated the BigInt serialization error. Node 8.1.1 returned enabled ' +
          JSON.stringify(reduction.replay.candidate.output.value) + ' on the same frozen snapshot.'),
        reductionTrace(reduction, report.selected.report),
        dataTable(['Input structure', 'Generated', 'Minimized'],
          Object.keys(reduction.before).map(key => [
            key.replaceAll('_', ' '), reduction.before[key], reduction.after[key],
          ]), 'Historical reduction metrics'));
      const steps = element('details');
      steps.append(element('summary', 'Reduction decisions and replay evidence'),
        dataTable(['Edit', 'Decision', 'Canonical bytes'],
          reduction.history.map(step => [step.path.join(' / '), step.accepted ? 'Preserved signature' : 'Rejected',
            step.after.canonical_bytes]), 'Historical reduction decisions'),
        pretty({signature:reduction.signature, snapshot:reduction.replay.snapshot, attempts:reduction.replay.attempts}));
      const downloads = element('div', undefined, {class:'actions'});
      downloads.append(action('Download minimized witness', async downloadMessage => {
        downloadJSON('hydra-node-generated-273.json', reduction.fixture);
        downloadMessage.textContent = 'Minimized witness downloaded';
      }, status), action('Download investigation evidence', async downloadMessage => {
        downloadJSON('hydra-historical-investigation.json', report);
        downloadMessage.textContent = 'Investigation evidence downloaded';
      }, status));
      evidence.append(steps, downloads);
    }, status));
  const workspace = element('div', undefined, {class:'historical-workspace'});
  workspace.append(intro, inputIndex);
  intro.append(link('Open the saved reduction notebook →', '#notebook', 'notebook-jump'));
  section.append(workspace, status, evidence);
  return section;
}

const percent = value => value == null ? '—' : (value * 100).toFixed(1) + '%';
const signed = value => value == null ? '—' : (value > 0 ? '+' : '') + (value * 100).toFixed(1) + '%';
const flagPurpose = {
  hydra_gate_policy: 'Remote config · cohort size, SDK releases and thresholds for the experiment safety gate',
  hydra_cohort_gate: 'Release toggle · experiment safety gate, served to the experiment-owners segment',
  hydra_generator_strategy: 'Experiment · scenario generator used by each campaign',
};
const recommendations = {
  SHIP_VARIATION: 'Ship the variation', HOLD_GUARDRAIL_BREACHED: 'Hold · guardrail breached',
  KEEP_CONTROL: 'Keep control', COLLECTING_DATA: 'Collecting data', INCONCLUSIVE: 'Inconclusive',
  DO_NOT_ACT: 'Do not act · sample ratio mismatch', NO_RESULTS: 'No results yet',
};

async function experimentsView(token) {
  view.append(pageHeading('Experiments',
    'HYDRA runs on Flagsmith. Its own configuration lives in a self-hosted Flagsmith project. A Flagsmith Experiment chooses its scenario generator, and the safety gate checks whether an SDK upgrade would reshuffle a running experiment.'));
  if (!health.control_plane) {
    view.append(element('p', 'The Flagsmith control plane is not provisioned. Run python controlplane.py, then reload.', {role:'status'}));
    return;
  }
  const plane = element('section', undefined, {class:'experiment-panel', 'aria-labelledby':'plane-heading'});
  const planeBody = element('div', 'Reading HYDRA flags from Flagsmith…', {role:'status'});
  plane.append(element('h2', 'Flagsmith control plane', {id:'plane-heading'}), planeBody);
  const experiment = element('section', undefined, {class:'experiment-panel', 'aria-labelledby':'experiment-heading'});
  const experimentBody = element('div', 'Loading the Flagsmith experiment…', {role:'status'});
  experiment.append(element('h2', 'Experiment · generator strategy', {id:'experiment-heading'}), experimentBody);
  const safety = element('section', undefined, {class:'experiment-panel', 'aria-labelledby':'safety-heading'});
  const safetyBody = element('div');
  safety.append(element('h2', 'Experiment safety gate · SDK upgrades', {id:'safety-heading'}), safetyBody);
  const releases = element('section', undefined, {class:'experiment-panel', 'aria-labelledby':'matrix-heading'});
  const releasesBody = element('div', 'Loading the SDK release matrix…', {role:'status'});
  releases.append(element('h2', 'Every official SDK release vs this experiment', {id:'matrix-heading'}), releasesBody);
  const guard = element('section', undefined, {class:'experiment-panel', 'aria-labelledby':'guard-heading'});
  const guardBody = element('div', 'Connecting to the Flagsmith webhook…', {role:'status'});
  guard.append(element('h2', 'Edit guard · every Flagsmith edit, measured', {id:'guard-heading'}), guardBody);
  view.append(plane, guard, experiment, releases, safety);
  let safetyControls;
  let planeState, policyOpen = false;

  async function loadPlane() {
    const state = await api('control-plane');
    if (token !== generation) return;
    planeState = state;
    planeBody.replaceChildren(element('p', (state.connected ? 'Connected · local evaluation refreshes every 5 seconds · identity '
      : 'Flagsmith unreachable · using built-in defaults · identity ') + state.identity + ' · traits ' + JSON.stringify(state.traits), {class:'mono'}),
      dataTable(['Flag', 'What it controls in HYDRA', 'Enabled', 'Served value', 'Variant', 'Source'],
        Object.entries(state.flags).map(([name, flag]) => [name, flagPurpose[name] ?? '', flag.enabled ? 'On' : 'Off',
          name === 'hydra_gate_policy' ? 'JSON · ' + Object.keys(state.policy).length + ' keys' : JSON.stringify(flag.value),
          flag.variant ?? '—', flag.source + (flag.experiment ? ' · experiment ' + flag.experiment.name : '')]), 'HYDRA control-plane flags'));
    const policy = element('details');
    policy.open = policyOpen;
    policy.ontoggle = () => { policyOpen = policy.open; };
    policy.append(element('summary', 'Gate policy served by hydra_gate_policy · ' + state.policy_source), pretty(state.policy));
    const links = element('p');
    links.append(link('Edit these flags in Flagsmith ↗', state.dashboard), document.createTextNode('   '),
      link('Open the experiment in Flagsmith ↗', state.experiments_dashboard));
    planeBody.append(policy, links);
    if (state.dashboard_email) planeBody.append(element('p', 'Dashboard sign-in · ' + state.dashboard_email + ' · password in .hydra-local/control-plane.json', {class:'mono'}));
  }

  const trialStatus = element('p', '', {role:'status'});
  async function loadExperiment() {
    const data = await api('experiment');
    if (token !== generation) return;
    const record = data.experiment, decision = data.decision;
    experimentBody.replaceChildren();
    experimentBody.append(element('p', record.name + ' · ' + record.status + (record.started_at ? ' · started ' + record.started_at.slice(0, 16).replace('T', ' ') : ''), {class:'report-origin'}),
      element('p', record.hypothesis, {class:'report-intro'}));
    const banner = element('div', undefined, {class:'decision decision-' + decision.recommendation.toLowerCase()});
    banner.append(element('strong', recommendations[decision.recommendation] ?? decision.recommendation),
      element('span', decision.reason + (decision.as_of ? ' · Flagsmith results as of ' + decision.as_of.slice(11, 19) + ' UTC' : '')));
    experimentBody.append(banner);
    if (decision.metrics.length) {
      experimentBody.append(dataTable(['Metric', 'Expectation', 'Uniform (control)', 'Boundary-biased', 'Lift', '95% credible interval', 'Chance to win', 'HYDRA reading'],
        decision.metrics.map(row => [row.metric, row.expected_direction.replace('_', ' '),
          percent(row.control_rate) + ' of ' + row.control_n, percent(row.variant_rate) + ' of ' + row.variant_n,
          signed(row.lift), signed(row.ci_low) + ' to ' + signed(row.ci_high), percent(row.chance_to_win),
          row.verdict.replaceAll('_', ' ')]), 'Flagsmith experiment results'));
    }
    const enrolled = data.exposures?.payload?.timeseries?.points?.reduce((totals, point) => {
      for (const [key, count] of Object.entries(point.new_identities)) totals[key] = (totals[key] ?? 0) + count;
      return totals;
    }, {});
    if (enrolled) experimentBody.append(element('p', 'Exposures recorded by Flagsmith · ' + Object.entries(enrolled)
      .map(([key, count]) => key + ' ' + count).join(' · ') + ' · quarantined ' + (data.exposures.payload.excluded_identities ?? 0), {class:'mono'}));
    const controls = element('form', undefined, {class:'comparison-controls', 'aria-label':'Run experiment traffic'});
    controls.onsubmit = event => event.preventDefault();
    const campaigns = field(controls, 'Campaigns', 'number', '120');
    const cases = field(controls, 'Cases per campaign', 'number', '3');
    controls.append(action('Run trial campaigns', async () => {
      await api('experiment/trial', {campaigns:Number(campaigns.value), cases:Number(cases.value)});
      trialStatus.textContent = 'Trial running · every campaign is a Flagsmith identity…';
      pollTrial();
    }, trialStatus), action('Refresh results in Flagsmith', async () => {
      const result = await api('experiment/refresh', {});
      trialStatus.textContent = 'Results ' + result.results + ' · exposures ' + result.exposures + '. Flagsmith allows one refresh every 5 minutes.';
      setTimeout(() => loadExperiment().catch(() => {}), 2500);
    }, trialStatus));
    experimentBody.append(element('p', 'Each trial campaign is one Flagsmith identity. HYDRA calls get_experiment_flag to choose the generator and record the exposure. It then evaluates the generated cases in both official SDKs and sends override_branch_reached and default_branch_reached with track_event. No conversion rate is simulated.'),
      controls, trialStatus);
    const trial = data.last_trial;
    if (trial) experimentBody.append(element('h3', 'Last local trial · batch ' + trial.batch),
      dataTable(['Strategy served', 'Campaigns', 'Reached override', 'Reached default'], Object.entries(trial.summary).map(([name, row]) => [
        name, row.campaigns, row.override_reached + ' (' + percent(row.override_reached / row.campaigns) + ')',
        row.default_reached + ' (' + percent(row.default_reached / row.campaigns) + ')']), 'Local trial ledger'));
    if (record.status === 'running') experimentBody.append(shipPanel(decision));
    else experimentBody.append(element('p', 'This experiment has ended. Flagsmith now serves the shipped value from the same flag.'));
    if (data.trial?.state === 'running') pollTrial();
  }

  function shipPanel(decision) {
    const panel = element('details', undefined, {class:'ship-panel'});
    panel.append(element('summary', 'Ship a variation with the same flag · requires human approval'));
    const form = element('form', undefined, {class:'comparison-controls'});
    form.onsubmit = event => event.preventDefault();
    const choice = element('select');
    for (const [value, name] of [['control', 'Keep uniform (control)'], ['boundary_biased', 'Ship boundary-biased']]) choice.append(element('option', name, {value}));
    choice.value = decision.recommendation === 'SHIP_VARIATION' ? 'boundary_biased' : 'control';
    const label = element('label', 'Decision');
    label.append(choice);
    form.append(label);
    const confirmation = field(form, 'Type SHIP and the variant key to confirm', 'text', '');
    const status = element('p', '', {role:'status'});
    form.append(action('Approve and ship', async () => {
      const result = await api('experiment/ship', {variant:choice.value, approved:true, confirmation:confirmation.value.trim()});
      status.textContent = 'Experiment ' + result.status + ' · Flagsmith now serves ' + result.serves + ' to every campaign.';
      await loadPlane();
    }, status));
    panel.append(element('p', 'HYDRA moves the experiment rollout to the chosen value, updates the environment default and completes the experiment through the Flagsmith Admin API. Campaigns read the same flag afterwards.'), form, status);
    return panel;
  }

  function pollTrial() {
    clearInterval(campaignPoll);
    campaignPoll = setInterval(async () => {
      try {
        const data = await api('experiment');
        if (token !== generation) return clearInterval(campaignPoll);
        const trial = data.trial;
        if (trial.state === 'running') trialStatus.textContent = 'Trial running · ' + trial.done + ' / ' + trial.total + ' campaigns evaluated';
        else {
          clearInterval(campaignPoll);
          trialStatus.textContent = trial.state === 'completed' ? 'Trial finished. Events are batched to Flagsmith; refresh results to recompute statistics.'
            : 'Trial ' + trial.state + (trial.error ? ' · ' + trial.error : '');
          await loadExperiment();
          trialStatus.textContent = trial.state === 'completed' ? 'Trial finished. Refresh results in Flagsmith to recompute statistics.' : trialStatus.textContent;
        }
      } catch (error) { trialStatus.textContent = error.message; }
    }, 1500);
  }

  function renderSafety() {
    safetyBody.replaceChildren();
    const gateFlag = planeState?.flags?.hydra_cohort_gate;
    if (gateFlag && !gateFlag.enabled) {
      safetyBody.append(element('p', 'Turned off for this workbench identity by the Flagsmith flag hydra_cohort_gate.'));
      return;
    }
    safetyBody.append(element('p', 'HYDRA captures the live environment document that contains the running experiment, evaluates the same cohort in each SDK and checks whether the upgrade moves identities between variations or loses the variant keys that exposure events need.'));
    const form = element('form', undefined, {class:'comparison-controls'});
    form.onsubmit = event => event.preventDefault();
    const names = {python:'Python ' + (health.versions?.python ?? ''), '8.1.0':'Node 8.1.0', '8.1.1':'Node 8.1.1', current:'Node ' + (health.versions?.node ?? 'current')};
    const choose = (title, selected) => {
      const label = element('label', title);
      const input = element('select');
      for (const slot of health.cohort_slots ?? Object.keys(names)) input.append(element('option', names[slot] ?? slot, {value:slot}));
      input.value = selected;
      label.append(input);
      form.append(label);
      return input;
    };
    const baseline = choose('Baseline SDK', planeState?.policy?.baseline ?? '8.1.1');
    const candidate = choose('Candidate SDK', planeState?.policy?.candidate ?? 'current');
    const status = element('p', '', {role:'status'});
    const result = element('div');
    form.append(action('Check the live experiment cohort', async () => {
      status.textContent = 'Capturing the experiment and evaluating ' + (planeState?.policy?.cohort_identities ?? 400) + ' identities per SDK…';
      const data = await api('cohort-gate', {baseline:baseline.value, candidate:candidate.value});
      if (token !== generation) return;
      status.textContent = data.report.classification + ' · exit ' + data.exit_code + ' · policy from ' + data.policy_source;
      result.replaceChildren(...cohortReport(data));
    }, status));
    safetyBody.append(form, status, result);
    safetyControls = {
      check(release) {
        if (![...candidate.options].some(option => option.value === release)) candidate.append(element('option', release, {value:release}));
        candidate.value = release;
        safety.scrollIntoView({behavior:'smooth', block:'start'});
        form.querySelector('button')?.click();
      },
    };
  }

  let guardSeen;
  async function loadGuard() {
    const data = await api('edit-guard');
    if (token !== generation) return;
    const key = JSON.stringify(data.events?.[0] ?? null) + data.state;
    if (key === guardSeen) return;
    guardSeen = key;
    const items = [element('p', data.state === 'watching'
      ? 'Self-hosted Flagsmith calls HYDRA through a signed environment webhook on every flag change. HYDRA re-captures the environment and measures how many of '
        + data.cohort + ' experiment identities changed variation because of that edit.'
      : 'Edit guard ' + data.state + (data.reason ? ' · ' + data.reason : ''))];
    const latest = data.events?.find(event => !event.already_measured);
    if (latest && !latest.error) {
      const banner = element('div', undefined, {class:'decision ' + (latest.moved_variant ? 'decision-hold_guardrail_breached' : 'decision-ship_variation')});
      banner.append(element('strong', latest.moved_variant
          ? 'Last edit moved ' + latest.moved_variant + ' of ' + latest.cohort + ' users (' + percent(latest.moved_share) + ') between variations'
          : 'Last edit moved nobody in the running experiment'),
        element('span', latest.feature + ' · detected by ' + (latest.source ?? 'webhook') + (latest.changed_by ? ' · by ' + latest.changed_by : '') + ' · ' + latest.at.replace('T', ' ').replace('Z', ' UTC')));
      items.push(banner);
    }
    if (data.events?.length) items.push(dataTable(['When (UTC)', 'Detected by', 'Flag edited', 'Changed by', 'Users moved', 'Share'],
      data.events.map(event => event.error ? [event.at.slice(11, 19), event.source ?? 'webhook', event.feature, '—', 'error', event.error]
        : [event.at.slice(11, 19), (event.source ?? 'webhook') + (event.already_measured ? ' · already measured' : ''), event.feature,
           event.changed_by ?? '—', event.moved_variant + ' / ' + event.cohort, percent(event.moved_share)]), 'Flagsmith edits measured by HYDRA'));
    if (data.state === 'watching') items.push(element('p', 'Missed webhooks are caught by re-capturing the environment every ' + data.reconcile_seconds
      + ' s; edits made while HYDRA was offline are measured at startup against the last persisted state. Last check ' + (data.checked_at ?? '—').replace('T', ' ').replace('Z', ' UTC') + '.', {class:'mono'}));
    else if (data.state === 'watching') items.push(element('p', 'No edits yet. Change any flag in the Flagsmith dashboard and it appears here within seconds.', {class:'mono'}));
    guardBody.replaceChildren(...items);
  }

  const verdicts = {COHORT_STABLE:['safe', 'Safe'], COHORT_STABLE_ATTRIBUTION_GAINED:['safe', 'Safe'], REFERENCE:['reference', 'Reference'],
    ATTRIBUTION_LOST:['keys', 'No variant keys'], ATTRIBUTION_UNAVAILABLE:['keys', 'No variant keys'],
    COHORT_MOVED:['moved', 'Experiment invisible · users reassigned'], CANDIDATE_CRASHES:['crash', 'SDK crashes'], EXECUTION_FAILURE:['na', 'Not evaluated']};
  async function loadReleases() {
    const data = await api('sdk-matrix');
    if (token !== generation) return;
    releasesBody.replaceChildren(element('p', 'HYDRA installed every Node release from 5.0.0 to 9.5.0 and every Python release from 3.0.0 to 6.7.0 from npm and PyPI, and evaluated the same '
      + data.cohort_size + ' identities of the frozen experiment in each one. Reference: Python 6.7.0. Select a release to gate it against the live experiment.'));
    const legend = element('p', undefined, {class:'release-legend'});
    for (const [kind, label] of [['safe', 'Safe'], ['keys', 'No variant keys (exposures unattributable)'], ['moved', 'Experiment invisible: users reassigned'], ['crash', 'SDK crashes'], ['na', 'Not evaluated']])
      legend.append(element('span', label, {class:'chip chip-' + kind}));
    releasesBody.append(legend);
    for (const sdk of ['node', 'python']) {
      const rows = data.rows.filter(row => row.release.startsWith(sdk + '@'));
      const strip = element('div', undefined, {class:'release-strip', role:'list', 'aria-label':(sdk === 'node' ? 'Node' : 'Python') + ' SDK releases'});
      for (const row of rows) {
        const [kind, label] = verdicts[row.classification] ?? ['na', row.classification];
        const chip = element('button', row.release.split('@')[1], {type:'button', role:'listitem', class:'chip chip-' + kind,
          title: row.release + ' · ' + label + (row.moved_identities ? ' · ' + row.moved_identities + ' identities move' : '') + (row.reason ? ' · ' + row.reason : '')});
        chip.onclick = () => safetyControls?.check(row.release);
        strip.append(chip);
      }
      releasesBody.append(element('h3', sdk === 'node' ? 'Node SDK (flagsmith-nodejs · @flagsmith/nodejs)' : 'Python SDK (flagsmith)'), strip);
    }
    const counts = data.rows.reduce((totals, row) => { const kind = (verdicts[row.classification] ?? ['na'])[0]; totals[kind] = (totals[kind] ?? 0) + 1; return totals; }, {});
    releasesBody.append(element('p', data.rows.length + ' releases · safe ' + (counts.safe ?? 0) + ' · no variant keys ' + (counts.keys ?? 0)
      + ' · experiment invisible ' + (counts.moved ?? 0) + ' · crashes ' + (counts.crash ?? 0) + ' · not evaluated ' + (counts.na ?? 0), {class:'mono'}));
  }

  function cohortReport({report, exit_code, fixture}) {
    const items = [];
    const banner = element('div', undefined, {class:'decision ' + (exit_code === 0 ? 'decision-ship_variation' : 'decision-hold_guardrail_breached')});
    banner.append(element('strong', report.classification.replaceAll('_', ' ')), element('span', report.reason.replaceAll('_', ' ') + '.'));
    items.push(banner);
    const suggestion = report.suggestion;
    if (suggestion) {
      const advice = element('div', undefined, {class:'decision ' + (suggestion.release ? 'decision-ship_variation' : 'decision-do_not_act')});
      advice.append(element('strong', suggestion.release ? 'Nearest safe release: ' + suggestion.release : 'No safe newer release found'),
        element('span', 'Gated against this same live experiment · checked ' + suggestion.tried.length + ' newer release(s): '
          + suggestion.tried.map(row => row.release.split('@')[1] + (row.exit_code === 0 ? ' ✓' : ' ✗')).join(' · ')));
      items.push(advice);
    }
    if (report.sdks) items.push(dataTable(['SDK', 'Release', 'Status', 'Values served', 'Variant keys reported'],
      Object.entries(report.sdks).map(([slot, row]) => [slot === report.baseline_slot ? 'Baseline' : slot === report.candidate_slot ? 'Candidate' : 'Reference',
        (row.sdk ?? '') + ' ' + (row.version ?? ''), row.status, row.values ? Object.entries(row.values).map(([k, v]) => k + ' ' + v).join(' · ') : row.reason ?? '—',
        row.variants ? Object.entries(row.variants).map(([k, v]) => k + ' ' + v).join(' · ') : '—']), 'Cohort evaluation by SDK'));
    if (report.moved_identities !== undefined) items.push(element('p', 'Moved identities ' + report.moved_identities + ' / ' + report.cohort_size
      + ' · attribution lost ' + report.attribution_lost + ' · gained ' + report.attribution_gained, {class:'mono'}));
    const health = report.split_health;
    if (health) items.push(element('p', 'Split health · observed ' + Object.entries(health.observed).map(([k, v]) => k + ' ' + v).join(' · ')
      + ' · χ² ' + health.chi_square + ' · p ' + health.p_value + (health.sample_ratio_mismatch ? ' · sample ratio mismatch' : ' · no sample ratio mismatch'), {class:'mono'}));
    if (report.what_if?.length) items.push(element('h3', 'What would an edit to the running experiment do?'),
      dataTable(['Edit', 'Identities that change variation', 'Share of cohort'], report.what_if.map(row => [row.edit, row.moved_variant, percent(row.moved_share)]),
        'Experiment edit impact'));
    const files = element('div', undefined, {class:'actions'});
    const saved = element('p', '', {role:'status'});
    files.append(action('Download cohort fixture for CI', async message => {
      downloadJSON('hydra-experiment-cohort.json', fixture);
      message.textContent = 'Fixture downloaded. Replay it offline with the command below.';
    }, saved), action('Download gate report', async message => {
      downloadJSON('hydra-cohort-gate.json', report);
      message.textContent = 'Report downloaded.';
    }, saved));
    items.push(files, saved, element('pre', 'python hydra.py cohort-gate hydra-experiment-cohort.json --baseline ' + report.baseline_slot + ' --candidate ' + report.candidate_slot + ' --summary'));
    return items;
  }

  try { await loadPlane(); } catch (error) { planeBody.textContent = error.message; }
  renderSafety();
  loadReleases().catch(error => { releasesBody.textContent = error.message; });
  let gateEnabled = planeState?.flags?.hydra_cohort_gate?.enabled;
  planePoll = setInterval(async () => {
    try {
      loadGuard().catch(() => {});
      await loadPlane();
      const enabled = planeState?.flags?.hydra_cohort_gate?.enabled;
      if (enabled !== gateEnabled) { gateEnabled = enabled; renderSafety(); }
    } catch (error) { /* keep the last flag readout */ }
  }, 3000);
  loadGuard().catch(error => { guardBody.textContent = error.message; });
  try { await loadExperiment(); } catch (error) { experimentBody.textContent = error.message; }
}

async function bench(id, token) {
  const runs = await api('runs');
  if (token !== generation) return;
  view.append(pageHeading('Experiment Bench',
    'Compare Python and Node on the same flags. Generate a campaign or inspect the checkout configuration from self-hosted Flagsmith.'));
  const live = element('details', undefined, {class:'live-sandbox'});
  live.append(element('summary', 'Self-hosted Flagsmith · ' + (health.sandbox_configured ? 'sandbox configured' : 'setup required')));
  const source = element('p');
  source.append(link('Open the local Flagsmith dashboard', 'http://localhost:' + (health.sandbox_port ?? 8000)));
  live.append(source);
  const liveResult = element('div', undefined, {role:'status'});
  const verify = action('Evaluate the live sandbox snapshot', async status => {
    liveResult.textContent = 'Capturing and evaluating the local environment…';
    try {
      const evidence = await api('sandbox/evaluate', {});
      liveResult.replaceChildren();
      for (const [label, report] of [['Default identity traits', evidence.default], ['Matching reviewer trait', evidence.matched]]) {
        const values = report.observation;
        liveResult.append(element('p', label + ' · ' + report.verdict
          + (values ? ' · Python ' + JSON.stringify(values.python.value) + ' · Node ' + JSON.stringify(values.node.value) : '')));
      }
      liveResult.append(element('p', 'Source · Live Flagsmith capture, evaluated offline by both SDKs.'));
      const observation = evidence.matched.observation;
      if (observation) liveResult.append(element('p', 'Snapshot SHA-256'), element('code', observation.python_snapshot));
      if (status) status.textContent = '';
    } catch (error) {
      liveResult.textContent = error.message;
      if (status) status.textContent = '';
    }
  });
  if (health.sandbox_configured) {
    const variants = element('div', undefined, {class:'captured-variants'});
    function renderVariants(result) {
      variants.replaceChildren(element('p', result.evaluated + ' / ' + result.requested + ' evaluated · ' +
        result.source + ' · ' + result.snapshot, {class:'mono'}),
        dataTable(['Input', 'Python', 'Node', 'Verdict'], result.evaluations.map(evaluation => [
          evaluation.label, evaluation.report.observation?.python.value ?? 'Unavailable',
          evaluation.report.observation?.node.value ?? 'Unavailable', evaluation.report.verdict,
        ]), 'Captured trait variants'));
    }
    const repeat = action('Replay frozen trait variants', async message => {
      const result = await api('sandbox/variants/' + repeat.dataset.snapshot + '/replay', {});
      renderVariants(result);
      save.disabled = !result.complete;
      message.textContent = '';
    });
    repeat.hidden = true;
    const save = action('Run portable checkout campaign', async message => {
      const result = await api('sandbox/variants/' + repeat.dataset.snapshot + '/campaign', {});
      if (token !== generation) return;
      message.textContent = '';
      location.hash = 'run/' + result.id;
    });
    save.hidden = true;
    live.append(verify, liveResult, action('Evaluate captured trait variants', async message => {
      const result = await api('sandbox/variants', {});
      renderVariants(result);
      repeat.dataset.snapshot = result.snapshot;
      repeat.hidden = false;
      save.hidden = false;
      save.disabled = !result.complete;
      message.textContent = '';
    }), repeat, save, variants);
  }
  else live.append(element('p', 'To connect the disposable sandbox, run python sandbox_smoke.py --connect-workbench.'));
  const form = element('form', undefined, {class:'campaign-instrument','aria-label':'Configure campaign'});
  const seed = field(form, 'Seed', 'number', '2718');
  const count = field(form, 'Cases', 'number', '6');
  const family = element('select');
  for (const value of ['Core families', ...(health.families ?? [])]) family.append(element('option', value));
  const label = element('label', 'Generator family');
  label.append(family);
  form.append(label);
  const strategy = element('select');
  for (const [value, name] of [['flagsmith', 'Chosen by Flagsmith experiment'], ['uniform', 'Uniform'],
    ['boundary-biased', 'Boundary-biased']]) strategy.append(element('option', name, {value}));
  if (!health.control_plane) strategy.value = 'uniform';
  const strategyLabel = element('label', 'Generator strategy');
  strategyLabel.append(strategy);
  form.append(strategyLabel);
  const diagnostics = element('details', undefined, {class: 'diagnostics'});
  diagnostics.append(element('summary', 'Diagnostics'));
  const injected = field(diagnostics, 'Inject a controlled fault ', 'checkbox', 'yes');
  diagnostics.append(element('small', 'Flips an SDK result after evaluation to test the evidence workflow.'));
  form.append(diagnostics);
  form.append(element('button', 'Start campaign', {class:'primary'}));
  const status = feedback();
  form.onsubmit = async event => {
    event.preventDefault();
    const submit = form.querySelector('button');
    submit.disabled = true;
    try {
      const run = await api('runs', {seed: Number(seed.value), count: Number(count.value),
        inject: injected.checked, families: family.selectedIndex ? [family.value] : health.default_families,
        strategy: strategy.value});
      location.hash = 'run/' + run.id;
    } catch (error) { status.textContent = error.message; }
    finally { submit.disabled = false; }
  };
  const replayFixture = action("Replay reviewed fixture", async message => {
    const result = await api("reviewed-fixture/replay", {});
    message.textContent = "Matching-segment fixture · "
      + (result.report.contract_verdict ?? result.report.verdict)
      + " · exit " + result.exit_code;
  });
  const history = element('details');
  history.append(element('summary', 'Campaign history'));
  for (const run of runs) {
    const item = element('p');
    item.append(link(runLabel(run) + ' · ' + coverageSummary(run), '#run/' + run.id));
    history.append(item);
  }
  const tools = element("div", undefined, {class: "bench-tools"});
  tools.append(history, live, replayFixture, link('Node upgrade gate', '#upgrade'));
  if (!id && !runs.length) {
    const empty = element('section', undefined, {class:'empty-ledger'});
    empty.append(element('h2', 'Execution ledger'), element('p', 'Start a campaign to compare Python and Node. Each case will show both outputs, its snapshot and any disagreement.'));
    empty.append(link('Explore a saved upgrade investigation', '#upgrade'));
    view.append(form, status, tools, empty);
    return;
  }
  id ??= runs[0].id;
  const heading = element('div', undefined, {class:'ledger-head'});
  const state = element('p', '', {role:'status'});
  const filter = element('select', undefined, {'aria-label':'Classification filter'});
  for (const name of ['All outcomes', 'Differences', 'Errors', 'Inconclusive']) filter.append(element('option', name));
  heading.append(element('h2', 'Execution ledger'), filter);
  const container = element('div', undefined, {class:'table'});
  const table = element('table');
  const header = table.createTHead().insertRow();
  for (const name of ['Case', 'Generator family', 'Snapshot', 'Python', 'Node', 'Checks', 'Classification', 'Time']) {
    header.append(element('th', name, {scope:'col'}));
  }
  const body = table.createTBody();
  const cancel = action('Cancel campaign', async () => {
    await api('runs/' + id + '/cancel', {});
    await refresh();
  });
  const warning = element('p', notice, {class:'signal', hidden:''});
  const tally = element('p', undefined, {class:'mono'});
  const semantic = element('details', undefined, {class:'semantic-evidence'});
  const semanticBody = element('section');
  semantic.append(element('summary', 'Semantic coverage'), semanticBody);
  const coverageStrip = element('div', undefined, {class:'coverage-strip', role:'img'});
  const coverage = element('section', undefined, {class:'coverage-readout','aria-label':'Campaign coverage'});
  const fraction = element('div', undefined, {class:'coverage-fraction','aria-hidden':'true'});
  const progress = element('div', undefined, {class:'coverage-progress'});
  progress.append(state, coverageStrip, tally);
  coverage.append(fraction, progress);
  const launcher = element('section', undefined, {class:'campaign-launcher','aria-label':'New campaign'});
  launcher.append(element('h2','New campaign'), form);
  const newCampaign = element('button','New campaign ↓', {type:'button',class:'new-campaign'});
  newCampaign.onclick = () => seed.focus();
  const controls = element('div', undefined, {class:'ledger-controls'});
  controls.append(filter, newCampaign);
  heading.append(controls);
  view.append(heading, coverage, warning, cancel, tools, status, semantic, container, launcher);
  container.append(table);
  let run;
  function sdkCell(row, result) {
    const cell = row.insertCell();
    if (!result || !result.found) {
      cell.textContent = result ? 'Flag missing' : 'Unavailable';
      return;
    }
    cell.append(element('span', result.valuePresent ? JSON.stringify(result.value) : 'No value'),
      element('small', result.enabled ? 'Enabled' : 'Disabled', {class:'flag-state'}));
  }
  function renderRows() {
    body.replaceChildren();
    for (const record of run.cases) {
      const {scenario, report} = record;
      const groups = {Differences:['CONFIRMED_MISMATCH','METAMORPHIC_VIOLATION','INJECTED_FAULT'],
        Errors:['SDK_ERROR','INFRA_ERROR','TIMEOUT','INVALID_SCENARIO'], Inconclusive:['INCOMPARABLE','UNSTABLE']};
      if (filter.selectedIndex && !(groups[filter.value] ?? [filter.value]).includes(report.verdict)) continue;
      const row = body.insertRow();
      const first = row.insertCell();
      first.append(link(String(scenario.index + 1), '#case/' + record.id));
      row.insertCell().textContent = scenario.family;
      row.insertCell().textContent = report.observation?.python_snapshot?.slice(0, 10) ?? '—';
      sdkCell(row, report.observation?.python);
      sdkCell(row, report.observation?.node);
      for (const value of [String(Object.keys(report.relations ?? {}).length), report.verdict, report.duration_ms + ' ms']) {
        row.insertCell().textContent = value;
      }
      if (report.verdict !== 'PASS') row.cells[6].className = 'signal';
    }
    if (run.cases.length && !body.rows.length) {
      const cell = body.insertRow().insertCell();
      cell.colSpan = header.cells.length;
      cell.textContent = 'No cases match this filter.';
    }
  }
  let refreshSequence = 0;
  async function refresh() {
    const sequence = ++refreshSequence;
    const next = await api('runs/' + id);
    if (token !== generation || sequence !== refreshSequence) return;
    run = next;
    const allPassed = run.cases.length && run.cases.every(record => record.report.verdict === "PASS");
    state.textContent = runLabel(run) + ' · ' + coverageSummary(run)
      + (run.state === "completed" && allPassed ? ' · no disagreements observed' : '');
    const c = run.coverage;
    fraction.replaceChildren(element('strong', c.evaluated), element('span', ' / ' + c.requested),
      element('small', 'Cases evaluated'));
    coverageStrip.replaceChildren();
    coverageStrip.setAttribute('aria-label', c.evaluated + ' of ' + c.requested + ' distinct evaluations');
    for (let i = 0; i < c.requested; i++) {
      coverageStrip.append(element('i', undefined, {class:i < c.evaluated ? 'evaluated' : 'pending'}));
    }
    tally.textContent = (c.generated ?? 'Unknown') + ' candidates · ' + (c.distinct_valid ?? 'Unknown')
      + ' distinct valid · ' + (c.duplicates ?? 'Unknown') + ' duplicates · '
      + (c.rejected ?? 'Unknown') + ' rejected · ' + (c.skipped ?? 'Unknown') + ' skipped · '
      + c.evaluation_errors + ' evaluation errors';
    const currentHistory = history.querySelector('a[href="#run/' + id + '"]');
    if (currentHistory) currentHistory.textContent = runLabel(run) + ' · ' + coverageSummary(run);
    warning.hidden = !run.settings.inject;
    cancel.hidden = !active.includes(run.state);
    for (const verdict of new Set(run.cases.map(record => record.report.verdict))) {
      if (![...filter.options].some(option => option.value === verdict)) filter.append(element('option', verdict));
    }
    renderRows();
    renderSemantic(semanticBody, run.semantic_coverage);
    if (!active.includes(run.state)) stopFeed();
  }
  filter.onchange = renderRows;
  await refresh();
  if (token === generation && run && active.includes(run.state)) {
    stream = new EventSource('/api/runs/' + id + '/events');
    const update = () => refresh().catch(error => { status.textContent = error.message; });
    stream.onmessage = update;
    campaignPoll = setInterval(update, 2000);
    stream.onerror = () => { if (active.includes(run.state)) state.textContent += state.textContent.endsWith(' · reconnecting') ? '' : ' · reconnecting'; };
  }
}

function caseProof(report) {
  const observation = report.observation;
  if (!observation) {
    return element('p', 'Evaluation unavailable · ' + [report.evaluator, report.exception, report.verdict].filter(Boolean).join(' · '),
      {class:'comparison', role:'status'});
  }
  const comparable = observation.mode === 'offline'
    && observation.python_snapshot === observation.node_snapshot
    && observation.python.found && observation.node.found;
  const proof = element('section', undefined, {class:'case-proof', 'aria-label':'SDK comparison'});
  const fields = ['found', 'enabled', 'valuePresent', 'value', 'variant'];
  const differing = fields.find(key => JSON.stringify(observation.python[key]) !== JSON.stringify(observation.node[key]));
  const field = comparable && differing ? differing : 'value';
  const names = {found:'Flag found', enabled:'Enabled', valuePresent:'Value present', value:'Flag value', variant:'Variant'};
  const outputs = element('div', undefined, {class:'release-pair case-readout'});
  for (const [label, sdk] of [['Python','python'], ['Node','node']]) {
    const value = observation[sdk][field];
    const side = element('div', undefined, {class:'release-side'});
    side.append(element('span', label + ' ' + (report.versions?.[sdk] ?? '')),
      element('strong', JSON.stringify(value) ?? 'Absent'),
      element('small', names[field] + (comparable && differing ? ' differs' : '')));
    outputs.append(side);
  }
  proof.append(outputs);
  proof.append(element('p', comparable ? 'Shared snapshot · ' + observation.python_snapshot
    : 'Comparison blocked · inspect both snapshots and flag availability', {class:'comparison mono'}));
  const table = element('table', undefined, {class:'proof-table'});
  const heading = table.createTHead().insertRow();
  for (const title of ['Observed field', 'Python ' + (report.versions?.python ?? ''), 'Node ' + (report.versions?.node ?? '')]) {
    heading.append(element('th', title, {scope:'col'}));
  }
  const body = table.createTBody();
  for (const [key, label] of [['found','Flag found'], ['enabled','Enabled'], ['valuePresent','Value present'], ['value','Value'], ['variant','Variant']]) {
    const row = body.insertRow();
    row.append(element('th', label, {scope:'row'}));
    const values = [observation.python[key], observation.node[key]].map(value => JSON.stringify(value) ?? 'Absent');
    if (comparable && values[0] !== values[1]) row.className = 'divergent';
    for (const value of values) row.append(element('td', value));
    if (row.className) row.cells[0].append(element('small', ' · differs'));
  }
  proof.append(table);
  return proof;
}

function lazyEvidence(title, path, render) {
  const panel = element('details');
  const content = element('div', '', {role:'status'});
  panel.append(element('summary', title), content);
  let loaded = false;
  panel.addEventListener('toggle', async () => {
    if (!panel.open || loaded) return;
    loaded = true;
    content.textContent = 'Loading…';
    try { content.replaceChildren(...render(await api(path))); }
    catch (error) { content.textContent = error.message; loaded = false; }
  });
  return panel;
}

async function record(id, reduction, token) {
  const data = await api('cases/' + id);
  if (token !== generation) return;
  const {scenario, report} = data;
  view.append(pageHeading(reduction ? 'Reduction Record' : 'Case Record',
    scenario.feature + ' · ' + scenario.family + ' · ' + (scenario.live_snapshot ? scenario.input_label : 'seed ' + scenario.seed),
    link('← ' + (reduction ? 'Case record' : 'Execution ledger'), reduction ? '#case/' + id : '#run/' + data.run)));
  if (scenario.injected) view.append(element('p', notice, {class:'signal'}));
  if (scenario.live_snapshot) view.append(element('p', 'Portable checkout configuration verified against live snapshot ' +
    scenario.live_snapshot, {class:'mono comparison'}));
  const actions = element('div', undefined, {class:'actions'});
  if (!reduction) {
    actions.append(action('Replay', async status => {
      const result = await api('cases/' + id + '/replay', {});
      status.textContent = result.verdict + (result.reproduced ? ' · signature reproduced' : '');
    }));
    if (['INJECTED_FAULT','CONFIRMED_MISMATCH','METAMORPHIC_VIOLATION'].includes(report.verdict)) {
      actions.append(action('Minimize', async status => {
        const result = await api('cases/' + id + '/minimize', {});
        status.textContent = result.status;
        location.hash = 'reduction/' + id;
      }));
    }
    if (data.reduction) actions.append(link('Reduction record', '#reduction/' + id, 'action'));
  }
  actions.append(link('Export evidence', '/api/cases/' + id + '/evidence', 'action'));
  if (scenario.family === 'sandbox-regression' && !reduction)
    actions.append(link('Compare Node releases', '#upgrade/' + id, 'action'));
  const status = feedback();
  if (data.last_replay && !reduction) {
    status.textContent = "Last replay · " + data.last_replay.verdict
      + (data.last_replay.reproduced ? " · signature reproduced" : "");
  }
  const replayCommand = 'python hydra.py replay hydra-' + id + '.json';
  actions.append(action('Copy replay command', async message => {
    await navigator.clipboard.writeText(replayCommand);
    message.textContent = 'Replay command copied. Download the evidence first.';
  }));
  const instructions = element('details');
  instructions.append(element('summary', 'Replay and CI'), element('pre', replayCommand + '\n' + replayCommand + ' --ci'),
    element('p', 'CI exit 0 means checks passed. Exit 1 means a supported assertion failed. Exit 2 means the result is inconclusive or unavailable.'));
  view.append(actions, status);
  const artifacts = element('section', undefined, {class:'artifact-inspector', 'aria-label':'Evidence artifacts'});
  artifacts.append(instructions,
    lazyEvidence('Inspect replay fixture', 'cases/' + id + '/fixture', fixture => [pretty(fixture)]),
    lazyEvidence('Inspect SDK-spec candidate', 'cases/' + id + '/spec', proposal => {
      const items = [element('p', proposal.status + ' · ' + proposal.reason)];
      if (proposal.basis) items.push(link('Pinned SDK-spec behavior', proposal.basis));
      if (proposal.gherkin) items.push(element('pre', proposal.gherkin),
        action('Download proposed Gherkin', async message => {
          downloadFile('hydra-' + id + '.feature', proposal.gherkin, 'text/plain;charset=utf-8');
          message.textContent = 'Gherkin proposal downloaded for review.';
        }));
      return items;
    }));
  if (reduction) {
    const reduced = data.reduction;
    if (!reduced) { view.append(element('p', 'No reduction recorded.')); return; }
    view.append(element('h2', reduced.status), element('p', reduced.history.length + ' attempted edits'));
    if (reduced.complexity) view.append(element('p', reduced.complexity.original + ' → '
      + reduced.complexity.final + ' canonical JSON bytes', {class:'mono'}));
    if (reduced.scenario) {
      const finalScenario = element('details');
      finalScenario.append(element('summary', 'Final replayable scenario'), pretty(reduced.scenario));
      view.append(finalScenario);
    }
    if (reduced.result?.signature) {
      const final = element('details');
      final.append(element('summary', 'Final replay · ' + reduced.result.verdict), pretty(reduced.result));
      view.append(final);
    }
    for (const step of reduced.history) {
      const row = element('details');
      const detail = (step.accepted ? 'Retained · ' : 'Rejected · ') + step.edit
        + ' · ' + step.before_bytes + ' → ' + step.after_bytes + ' bytes';
      row.append(element('summary', detail), element('p', step.preserved_signature
        ? 'Original failure signature preserved' : 'Original failure signature not preserved'));
      if (step.change) {
        const change = element('div', undefined, {class:'reduction-diff'});
        for (const [label, value] of [['Before', step.change.before], ['Candidate', step.change.after]]) {
          const side = element('div');
          side.append(element('b', label), value === undefined ? element('pre', '(removed)') : pretty(value));
          change.append(side);
        }
        row.append(element('code', step.change.path.join(' / ')), change);
      }
      row.append(caseProof(step.result), pretty({candidate_hash:step.candidate_hash, signature:step.result.signature}));
      view.append(row);
    }
    view.append(artifacts);
    return;
  }
  view.append(element('h2', report.verdict));
  if (report.verdict === 'CONFIRMED_MISMATCH') {
    view.append(element('p', 'The observed difference reproduced three times. Expected behavior requires spec review.'));
  }
  view.append(caseProof(report));
  const documentRecord = element('details');
  documentRecord.append(element('summary', 'Scenario configuration'), pretty(scenario.document));
  view.append(documentRecord);
  const evidence = element('details');
  evidence.append(element('summary', 'Proof record · hashes, identity, traits and repeat signatures'),
    pretty({identity:scenario.identity, traits:scenario.traits, ...report}));
  view.append(evidence, artifacts);
}

async function route() {
  stopFeed();
  const token = ++generation;
  view.replaceChildren();
  const [page, id] = location.hash.slice(1).split('/');
  for (const tab of document.querySelectorAll('header nav a')) {
    if (tab.hash === (['upgrade','notebook','experiments'].includes(page) ? '#' + page : '#bench')) tab.setAttribute('aria-current','page');
    else tab.removeAttribute('aria-current');
  }
  try {
    if (page === 'experiments') await experimentsView(token);
    else if (page === 'notebook') await notebookView(token,id);
    else if (page === 'upgrade') await upgradeView(token,id);
    else if (page === 'case' || page === 'reduction') await record(id, page === 'reduction', token);
    else await bench(page === 'run' ? id : undefined, token);
  } catch (error) {
    if (token === generation) view.append(element('p', error.message, {role:'alert'}));
  }
}
try {
  health = await api('health');
  document.querySelector('#health').textContent = 'Local SDKs · Python ' + health.versions.python + ' / Node ' + health.versions.node;
} catch (error) {
  document.querySelector('#health').textContent = error.message;
}
window.addEventListener('hashchange', route);
route();
