import { expect, test, type Page } from '@playwright/test';
import { somarDias } from '../../lib/datas.ts';
import { semanaDiaMes } from '../../lib/formato.ts';
import { desviar, entrar, semFalhasDeAcesso, TELAS } from './comum.ts';

// Uma sessão por teste: as falhas pedidas aqui não atingem os outros.
test.use({ storageState: { cookies: [], origins: [] } });

const h1 = (page: Page) => page.getByRole('heading', { level: 1 });
const menu = (page: Page) => page.getByRole('navigation', { name: 'Telas' });
const COM_DADOS = TELAS.filter((t) => t.consulta);

test.beforeEach(async ({ page }) => {
  await entrar(page);
  await expect(page).toHaveURL('/');
});

test('com o backend falhando, cada tela explica o erro, mantém o menu e se recupera', async ({ page }) => {
  for (const { rota, consulta, titulo } of COM_DADOS) {
    await desviar(page, { [consulta!]: { codigo: 500 } });
    await page.goto(rota);
    await expect(h1(page)).toHaveText('Não deu para carregar esta tela');
    await expect(menu(page).getByRole('link')).toHaveCount(TELAS.length);
    await desviar(page, {});
    await page.getByRole('button', { name: 'Tentar de novo' }).click();
    await expect(h1(page)).toHaveText(titulo);
  }
});

test('uma falha no topo ou no detalhe não derruba o restante', async ({ page }) => {
  await desviar(page, { '/api/garmin': { codigo: 500 }, '/api/sincronizacao': { codigo: 500 } });
  for (const { rota, titulo } of TELAS) {
    await page.goto(rota);
    await expect(h1(page)).toHaveText(titulo);
  }
  await desviar(page, { '/api/situacao': { codigo: 500 } });
  for (const { rota, titulo } of TELAS) {
    await page.goto(rota);
    await expect(h1(page)).toHaveText(titulo);
  }
  await page.goto('/atividades');
  const linha = page.locator('tbody tr').nth(2).getByRole('link');
  const id = new URL((await linha.getAttribute('href'))!, 'http://localhost').searchParams.get('id');
  await desviar(page, { [`/api/atividades/${id}`]: { codigo: 500 } });
  await page.goto(`/atividades?id=${id}`);
  await expect(page.getByRole('region', { name: 'Detalhe da atividade' }).getByRole('alert')).toContainText('Não deu para mostrar esta parte');
  await expect(page.locator('tbody tr')).toHaveCount(12);
});

test('um treino sem GPS avisa no lugar do mapa', async ({ page }) => {
  await page.goto('/atividades');
  const id = new URL((await page.locator('tbody tr').first().getByRole('link').getAttribute('href'))!, 'http://localhost').searchParams.get('id');
  await desviar(page, { [`/api/atividades/${id}`]: { corpo: { percurso: [] } } });
  await page.reload();
  const detalhe = page.getByRole('region', { name: 'Detalhe da atividade' });
  await expect(detalhe).toContainText('Sem dado de GPS.');
  await expect(detalhe.getByRole('button', { name: 'Mostrar ruas' })).toHaveCount(0);
  await expect(page.getByRole('region', { name: 'Gráficos e medidas' })).toContainText('Ritmo por quilômetro');
});

test('um nome comprido sem espaços quebra em vez de alargar a página', async ({ page }) => {
  await page.goto('/atividades');
  const id = new URL((await page.locator('tbody tr').first().getByRole('link').getAttribute('href'))!, 'http://localhost').searchParams.get('id');
  const nome = 'treino_inventado_'.repeat(5);
  await desviar(page, { [`/api/atividades/${id}`]: { corpo: { nome } } });
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto(`/atividades?id=${id}`);
  await expect(page.getByRole('region', { name: 'Gráficos e medidas' })).toContainText(nome);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test('o que o relógio não mediu não aparece como zero', async ({ page }) => {
  const analise = page.getByRole('region', { name: 'Gráficos e medidas' });
  await page.goto('/atividades');
  const id = new URL((await page.locator('tbody tr').first().getByRole('link').getAttribute('href'))!, 'http://localhost').searchParams.get('id');
  const nomes = ['fc_maxima', 'efeito_aerobico', 'efeito_anaerobico', 'calorias_kcal', 'respiracao_media', 'cadencia_media', 'cadencia_maxima', 'passada_mm', 'contato_solo_ms', 'oscilacao_vertical_mm', 'razao_vertical_pct', 'subida_m', 'descida_m', 'altitude_maxima_m', 'velocidade_maxima_kmh', 'temperatura_media_c', 'potencia_media', 'potencia_maxima', 'potencia_normalizada', 'limiar_potencia', 'intensidade', 'tss'];
  const vazias = Object.fromEntries(nomes.map((n) => [n, null]));
  await desviar(page, { [`/api/atividades/${id}`]: { corpo: { metricas: vazias, serie: null, voltas: [], deriva_pct: null } } });
  await page.reload();
  await expect(analise).toContainText('Sem outras medidas.');
  await expect(analise.locator('.medidas')).toHaveCount(0);
  await expect(analise.getByText('Ao longo do treino')).toHaveCount(0);
  await expect(analise.getByText(/^Voltas/)).toHaveCount(0);
  await semFalhasDeAcesso(page);
  // Só a subida: um percurso plano de verdade mostra zero, e o resto continua de fora.
  await desviar(page, { [`/api/atividades/${id}`]: { corpo: { metricas: { ...vazias, subida_m: 0 }, serie: null, voltas: [], deriva_pct: null } } });
  await page.reload();
  await expect(analise.locator('.medidas > div')).toHaveText(['Subida0 m']);
});

test('um dado inesperado em um bloco não derruba os outros', async ({ page }) => {
  // Um HRV absurdo em um dos dias impede só o gráfico de HRV de ser montado.
  const dias = Array.from({ length: 14 }, (_, i) => ({ data: `2026-12-${15 + i}`, sono_min: 400, hrv: i ? 60 : 1e15, fc_repouso: 50 }));
  await desviar(page, { '/api/hoje': { corpo: { dias } } });
  await page.goto('/');
  await expect(h1(page)).toHaveText(TELAS[0].titulo);
  await expect(page.locator('.secao').filter({ has: page.getByRole('heading', { name: 'HRV' }) }).getByRole('alert')).toBeVisible();
  await expect(page.locator('main').getByRole('alert')).toHaveCount(1);
  await expect(page.getByRole('figure', { name: 'Duração do sono' })).toBeVisible();
});

test('a carga absurda de um dia não derruba o restante de Treino', async ({ page }) => {
  const carga = Array.from({ length: 84 }, (_, i) => ({ data: '2026-12-28', curta: i ? 50 : 1e15, longa: 50 }));
  await desviar(page, { '/api/treino': { corpo: { carga } } });
  await page.goto('/treino');
  await expect(h1(page)).toHaveText(TELAS[1].titulo);
  await expect(page.locator('main').getByRole('alert')).toHaveCount(1);
});

test('sem nenhum dado, as telas explicam como conectar o Garmin', async ({ page }) => {
  await desviar(page, { '/api/situacao': { corpo: { origem: null, ultimo_dia: null } }, '/api/garmin': { corpo: { estado: 'desconectado', vence_em: null } } });
  for (const { rota } of TELAS) {
    await page.goto(rota);
    await expect(h1(page)).toHaveText('Conecte o Garmin para começar');
  }
  await page.getByRole('link', { name: 'Conectar o Garmin' }).click();
  await expect(h1(page)).toHaveText('Conexão com o Garmin');
});

test('com a chave salva e sem dados, as telas avisam que eles ainda vão chegar', async ({ page }) => {
  await desviar(page, { '/api/situacao': { corpo: { origem: null, ultimo_dia: null } }, '/api/garmin': { corpo: { estado: 'ativa' } } });
  await page.goto('/treino');
  await expect(h1(page)).toHaveText('Seus dados ainda não chegaram');
  for (const estado of ['vencida', 'recusada', 'ilegivel']) {
    await desviar(page, { '/api/situacao': { corpo: { origem: null, ultimo_dia: null } }, '/api/garmin': { corpo: { estado } } });
    await page.goto('/treino');
    await expect(h1(page)).toHaveText('Troque a chave para trazer os seus dados');
  }
});

test('com dados parciais, o que falta aparece como sem dado', async ({ page }) => {
  const noite = { sono_min: null, pontuacao: null, hrv: null, fc_repouso: null, body_battery: null, inicio: null, fim: null, fases: [], fases_em_ordem: true };
  await desviar(page, { '/api/hoje': { corpo: { noite, faixa_hrv: null, posicao_hrv: null, ultimo_treino: null } } });
  await page.goto('/');
  await expect(h1(page)).toHaveText('Ainda não há dados de sono desta noite');
  await expect(page.locator('.numero').filter({ hasText: 'Body Battery' }).locator('.valor')).toHaveText('sem dado');
});

test('a noite que ainda não chegou aparece como pendente, com a data da última', async ({ page }) => {
  await desviar(page, { '/api/hoje': { corpo: { noite_chegou: false, ultima_noite: '2026-12-28' } } });
  await page.goto('/');
  await expect(h1(page)).toHaveText('Ainda não há dados de sono desta noite');
  await expect(page.getByText('são da última noite registrada, a noite de domingo para segunda-feira, 28 de dezembro.')).toBeVisible();
  await desviar(page, { '/api/hoje': { corpo: { noite_chegou: false, ultima_noite: '2026-12-27' } } });
  await page.goto('/');
  await expect(page.getByText('A última noite registrada é a noite de sábado para domingo, 27 de dezembro.')).toBeVisible();
});

test('sem a ordem das fases, os horários da noite continuam na tela', async ({ page }) => {
  const noite = { sono_min: 420, pontuacao: 80, hrv: 60, fc_repouso: 48, body_battery: 80, inicio: '23:59', fim: '06:59', fases: [{ fase: 'leve', minutos: 420 }], fases_em_ordem: false };
  await desviar(page, { '/api/hoje': { corpo: { noite, hoje: '2026-12-30' } } });
  await page.goto('/');
  await expect(page.getByText('Das 23:59 às 06:59')).toBeVisible();
  // O treino de 27 não é chamado de "ontem" no dia 30.
  await expect(page.getByRole('heading', { name: 'Último treino: Longão' })).toBeVisible();
});

test('a frase de Hoje acompanha a posição do HRV', async ({ page }) => {
  for (const [posicao_hrv, fim] of [['abaixo', ' e o HRV está abaixo da sua faixa'], ['acima', ' e o HRV está acima da sua faixa'], [null, ' e o HRV foi de 58 ms, ainda sem faixa pessoal']]) {
    await desviar(page, { '/api/hoje': { corpo: { posicao_hrv } } });
    await page.goto('/');
    await expect(h1(page)).toHaveText(`Você dormiu 7 h 24 min${fim}`);
  }
});

test('as médias dizem de quantos dias foram feitas', async ({ page }) => {
  const dias = Array.from({ length: 14 }, (_, i) => ({ data: `2026-12-${15 + i}`, sono_min: i > 10 ? 400 : null, pontuacao: i > 11 ? 80 : null, hrv: 60, fc_repouso: i > 12 ? 50 : null }));
  await desviar(page, { '/api/hoje': { corpo: { dias, media_sono_14: 400, media_pontuacao_14: 80, media_fc_repouso_7: null } } });
  await page.goto('/');
  await expect(page.getByText('Média de 3 noites: 6 h 40 min')).toBeVisible();
  await expect(page.getByText('média de 2 noites: 80')).toBeVisible();
  await expect(page.locator('.numero').filter({ hasText: 'FC de repouso' })).toContainText('média ainda sem dado');
});

test('uma fase que o Garmin não informou não aparece como zero, e os horários ficam', async ({ page }) => {
  const noite = { sono_min: 420, pontuacao: 80, hrv: 60, fc_repouso: 48, body_battery: 80, inicio: '23:59', fim: '06:59', fases: [{ fase: 'leve', minutos: 420 }, { fase: 'acordado', minutos: 0 }], fases_em_ordem: false };
  await desviar(page, { '/api/hoje': { corpo: { noite } } });
  await page.goto('/');
  const fase = (nome: string) => page.locator('.fase').filter({ hasText: nome });
  await expect(fase('REM')).toContainText('sem dado');
  await expect(fase('Acordado')).toContainText('0 min');
  await desviar(page, { '/api/hoje': { corpo: { noite: { ...noite, fases: [] } } } });
  await page.goto('/');
  await expect(page.getByText('Das 23:59 às 06:59')).toBeVisible();
});

test('cada ponto dos gráficos de Hoje mostra a data e o valor', async ({ page }) => {
  const datas = Array.from({ length: 14 }, (_, i) => semanaDiaMes(somarDias('2026-12-15', i)));
  for (const [nome, valor, formato] of [['Duração do sono', '7 h 24 min', /^\d+ h \d\d min$/], ['HRV noturno', '58 ms', /^\d+ ms$/], ['Frequência cardíaca', '48 bpm', /^\d+ bpm$/]] as const) {
    const pontos = page.getByRole('figure', { name: nome }).locator('.coluna');
    await expect(pontos).toHaveCount(14);
    const dicas = (await pontos.locator('.dica').allTextContents()).map((d) => d.split('\n'));
    expect(dicas.map(([data]) => data)).toEqual(datas);
    for (const [, lido] of dicas) expect(lido).toMatch(formato);
    await pontos.last().hover();
    await expect(pontos.last().locator('.dica')).toBeVisible();
    await expect(pontos.last().locator('.dica')).toHaveText(`seg, 28 dez\n${valor}`);
  }
});

test('um treino sem FC nem potência diz o que falta', async ({ page }) => {
  await page.goto('/atividades?modalidade=pedal');
  const id = new URL((await page.locator('tbody tr').first().getByRole('link').getAttribute('href'))!, 'http://localhost').searchParams.get('id');
  await desviar(page, { [`/api/atividades/${id}`]: { corpo: { fc_media: null, potencia: null, zonas_min: null, trechos: [], trecho_km: null } } });
  await page.goto(`/atividades?modalidade=pedal&id=${id}`);
  const detalhe = page.getByRole('region', { name: 'Detalhe da atividade' });
  for (const rotulo of ['FC média', 'Potência']) {
    await expect(detalhe.locator('.mini').filter({ has: page.getByText(rotulo, { exact: true }) })).toContainText('sem dado');
  }
  await expect(detalhe).toContainText('Sem dado de frequência cardíaca.');
  await expect(page.getByRole('region', { name: 'Gráficos e medidas' })).toContainText('Sem dado de potência.');
  await desviar(page, { [`/api/atividades/${id}`]: { corpo: { trechos: [], trecho_km: null } } });
  await page.reload();
  await expect(page.getByRole('region', { name: 'Gráficos e medidas' })).toContainText('Sem dado de potência por trecho.');
});

test('o filtro sem resultados avisa', async ({ page }) => {
  await desviar(page, { '/api/atividades': { corpo: { total: 0, itens: [] } } });
  await page.goto('/atividades?modalidade=pedal');
  await expect(page.getByText('Nenhum treino encontrado.')).toBeVisible();
  await expect(page.getByRole('region', { name: 'Detalhe da atividade' })).toHaveCount(0);
});

test('o calendário soma os treinos do dia e mostra a carga sem depender da cor', async ({ page }) => {
  await page.goto('/calendario');
  const dias = page.locator('.mes .dia');
  await expect(page.getByText('Carga alta: 100 ou mais')).toBeVisible();
  const comTreino = dias.filter({ has: page.locator('.treino') });
  for (const dia of await comTreino.all()) await expect(dia.locator('.pontos')).toHaveText(/^•{1,3}$/);
  // Dias futuros não são links.
  await expect(page.locator('div.dia.futuro')).toHaveCount(3);
  await expect(page.locator('a.dia')).toHaveCount(28);
});

test('sem VO2 máx., a frase de Evolução usa outro indicador', async ({ page }) => {
  // Só o primeiro e o último mês têm ritmo.
  const meses = (primeiro: number | null, ultimo: number | null) =>
    Array.from({ length: 12 }, (_, i) => ({
      mes: `2026-${String(i + 1).padStart(2, '0')}-01`, vo2_corrida: null, vo2_pedal: null, potencia_20min: null,
      ritmo_leve_s_km: i === 0 ? primeiro : i === 11 ? ultimo : null,
    }));
  await desviar(page, { '/api/evolucao': { corpo: { meses: meses(345, 330) } } });
  await page.goto('/evolucao');
  await expect(h1(page)).toHaveText('Seu ritmo leve ficou 15 s/km mais rápido');
  await expect(page.getByText('O Garmin não informou o VO2 máx. neste período.')).toBeVisible();
  await expect(page.getByText('Ela exige um medidor de potência na bicicleta.')).toBeVisible();
  await desviar(page, { '/api/evolucao': { corpo: { meses: meses(null, 330) } } });
  await page.goto('/evolucao');
  await expect(h1(page)).toHaveText('Só há um mês de dados até agora');
  await desviar(page, { '/api/evolucao': { corpo: { meses: meses(null, null) } } });
  await page.goto('/evolucao');
  await expect(h1(page)).toHaveText('Ainda não há dados para mostrar a evolução');
});

test('com menos de dois longões, Comparar explica o que falta', async ({ page }) => {
  await desviar(page, { '/api/comparar': { corpo: { opcoes: [], a: null, b: null } } });
  await page.goto('/comparar');
  await expect(page.getByText('São necessários dois longões para comparar')).toBeVisible();
});

test('Recordes sem dados explica por que está vazio', async ({ page }) => {
  const potencia = [5, 1200].map((segundos) => ({ segundos, atual: null, anterior: null }));
  const corrida = [1000, 5000].map((metros) => ({ metros, atual: null, anterior: null, recente: false }));
  await desviar(page, { '/api/recordes': { corpo: { corrida, potencia } } });
  await page.goto('/recordes');
  await expect(h1(page)).toHaveText('Ainda não há recordes para mostrar');
  await expect(page.getByText('A curva exige um medidor de potência na bicicleta.')).toBeVisible();
  await desviar(page, { '/api/recordes': { corpo: { corrida, potencia: potencia.map((p) => ({ ...p, atual: 300 })) } } });
  await page.goto('/recordes');
  await expect(page.getByText('Ainda não há pedais com potência nos 90 dias anteriores para comparar.')).toBeVisible();
});

test('Metas mostra a estimativa, a falta dela e os estados', async ({ page }) => {
  const prova = { id: 1, nome: 'Meia da cidade', data: '2027-02-10', distancia_m: 21_100, tempo_desejado_s: 6300, ritmo_s_km: 299, dias_restantes: 45, estimativa_s: 6720, diferenca_s: 420 };
  const passada = { ...prova, id: 2, nome: 'Dez milhas', data: '2026-09-20', dias_restantes: -99, estimativa_s: null, diferenca_s: null };
  const meta = { id: 1, ano: 2026, medida: 'distancia_corrida', alvo: 1_000_000, sono_minimo_s: null, realizado: 1_010_000, falta: 0, percentual: 101, estado: 'atingida' };
  const meses = Array.from({ length: 12 }, (_, i) => ({ mes: `2026-${String(i + 1).padStart(2, '0')}-01`, estimativa_s: i > 8 ? 7000 - i * 20 : null }));
  const corpo = {
    ano: 2026, provas: [prova, passada], meses, base: { atividade_id: 1, data: '2026-12-10', tempo_10km_s: 3042 },
    metas: [meta, { ...meta, id: 2, medida: 'distancia_pedal', realizado: 500_000, falta: 500_000, percentual: 50, estado: 'em_andamento' }],
    longoes: [{ id: 5, data: '2026-12-20', distancia_m: 16_300 }],
  };
  const h1 = page.getByRole('heading', { level: 1 });
  await desviar(page, { '/api/metas': { corpo } });
  await page.goto('/metas');
  await expect(h1).toHaveText('Meia da cidade em 45 dias, com estimativa 7:00 acima da meta');
  await expect(page.getByText('Cálculo do painel, não do Garmin')).toBeVisible();
  await expect(page.getByText('em 50:42')).toBeVisible();
  await expect(page.getByText('16,3 km, 77%')).toBeVisible();
  await expect(page.getByRole('region', { name: 'Corrida em 2026' })).toContainText('Meta atingida');
  await expect(page.getByRole('region', { name: 'Pedal em 2026' })).toContainText('Falta: 500,0 km');
  await expect(page.getByRole('heading', { name: 'Provas que já passaram' })).toBeVisible();

  const semBase = { ...prova, estimativa_s: null, diferenca_s: null };
  await desviar(page, { '/api/metas': { corpo: { ...corpo, provas: [semBase], base: null, longoes: [], meses: meses.map((m) => ({ ...m, estimativa_s: null })) } } });
  await page.goto('/metas');
  await expect(h1).toHaveText('Meia da cidade em 45 dias');
  await expect(page.getByText('o painel não estima o tempo.')).toBeVisible();
  await expect(page.getByText('Nenhum longão nas últimas 8 semanas.')).toBeVisible();
});

test('com dados do relógio, cada tela e cada detalhe citam o Garmin como a fonte', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByText('Fonte: Garmin')).toHaveCount(0);
  await desviar(page, { '/api/situacao': { corpo: { origem: 'garmin' } } });
  for (const { rota } of TELAS) {
    await page.goto(rota);
    // Logo depois do título, como pede o guia de marca.
    await expect(page.locator('h1 + .fonte')).toHaveText('Fonte: Garmin');
    if (['/', '/atividades', '/calendario'].includes(rota)) await expect(page.locator('main .painel .fonte')).toHaveText('Fonte: Garmin');
  }
});

test('enquanto os dados não chegam, a tela mostra que está carregando', async ({ page }) => {
  await desviar(page, { '/api/treino': { espera: 2_000 } });
  await menu(page).getByRole('link', { name: 'Treino' }).click();
  await expect(page.getByText('Carregando os seus dados…')).toBeVisible();
  await expect(h1(page)).toHaveText(TELAS[0].titulo);
  await expect(h1(page)).toHaveText(TELAS[1].titulo);
  await expect(page.getByText('Carregando os seus dados…')).toHaveCount(0);
  await page.goto('/comparar');
  await desviar(page, { '/api/comparar': { espera: 2_000 } });
  await page.getByLabel('Treino B').selectOption({ index: 5 });
  await expect(page.getByText('Carregando os seus dados…')).toBeVisible();
  await expect(page).toHaveURL(/b=\d+/);
});

test('sem sessão, o servidor nega a tela antes de enviar qualquer parte dela', async ({ page }) => {
  await page.context().clearCookies();
  const r = await page.request.get('/treino', { maxRedirects: 0 });
  expect(r.status()).toBe(307);
});

test('um endereço com valor que não existe mostra o aviso com o menu', async ({ page }) => {
  for (const rota of ['/calendario?mes=2020-01', '/comparar?a=999999', '/calendario?mes=ontem']) {
    await page.goto(rota);
    await expect(h1(page)).toHaveText('Não há dados aqui');
    await expect(menu(page)).toBeVisible();
  }
});
