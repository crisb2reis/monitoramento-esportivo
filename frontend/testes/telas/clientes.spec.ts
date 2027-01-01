import { expect, test, type Page } from '@playwright/test';
import { desviar, entrar, semFalhasDeAcesso, TELAS } from './comum.ts';

const CLIENTE = 'sub-do-atleta@exemplo.invalid';
const linha = (page: Page) => page.getByRole('row', { name: CLIENTE });

async function semFalhasNosDoisTemas(page: Page) {
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme });
    await semFalhasDeAcesso(page);
  }
}

test('o administrador acompanha, muda o plano, suspende e reativa um cliente', async ({ page, browser }) => {
  // Uma conta Google nova cria a própria conta, e não vê a administração.
  const outro = await browser.newContext();
  const cliente = await outro.newPage();
  await entrar(cliente);
  await expect(cliente).toHaveURL('/');
  await expect(cliente.getByRole('link', { name: 'Garmin', exact: true })).toBeVisible();
  await expect(cliente.getByRole('link', { name: 'Clientes' })).toHaveCount(0);
  for (const rota of ['/clientes', '/clientes/1']) {
    await cliente.goto(rota);
    await expect(cliente.getByText(CLIENTE)).toHaveCount(0);
    await expect(cliente.getByRole('heading', { name: 'Clientes' })).toHaveCount(0);
  }

  await entrar(page, 'Outra pessoa');
  await page.getByRole('link', { name: 'Clientes' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Clientes');
  await expect(page.getByRole('row')).toHaveCount(3);
  await expect(linha(page)).toContainText('Em teste');
  await expect(page.getByRole('row', { name: 'sub-de-outra-pessoa' })).toContainText('Administrador');
  await semFalhasNosDoisTemas(page);

  await page.getByRole('combobox', { name: 'Plano' }).selectOption('Dois esportes');
  await page.getByRole('button', { name: 'Filtrar' }).click();
  await expect(page.getByText('Nenhuma conta com esses filtros.')).toBeVisible();
  await page.getByRole('link', { name: 'Limpar' }).click();
  await expect(page).toHaveURL('/clientes');
  await expect(page.getByRole('row')).toHaveCount(3);
  await page.getByLabel('E-mail ou número').fill('ATLETA');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: '1 conta encontrada' })).toBeVisible();
  await page.setViewportSize({ width: 360, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await linha(page).getByRole('link').click();

  await expect(page.getByRole('heading', { level: 1 })).toHaveText(CLIENTE);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await semFalhasNosDoisTemas(page);
  await page.getByRole('combobox', { name: 'Plano' }).selectOption('Um esporte');
  await page.getByRole('combobox', { name: 'Esporte' }).selectOption('Pedal');
  await page.getByLabel('Válido até').fill('2020-01-31');
  await page.getByRole('button', { name: 'Salvar plano' }).click();
  await expect(page.locator('.historico li')).toHaveCount(1);
  await expect(page.locator('.historico')).toContainText('Para: Um esporte (pedal), ativa, até 31/01/2020');
  await expect(page.locator('.minis')).toContainText('Vencido');
  await expect(page.getByRole('combobox', { name: 'Esporte' })).toHaveValue('pedal');

  // Com o plano vencido, as telas de dados levam à assinatura. Os próprios dados continuam ao alcance.
  const fechado = cliente.getByRole('heading', { level: 1, name: 'Sua assinatura não está mais valendo' });
  for (const { rota } of TELAS) {
    await cliente.goto(rota);
    await expect(cliente).toHaveURL('/assinatura');
    await expect(fechado).toBeVisible();
  }
  await semFalhasNosDoisTemas(cliente);
  await cliente.setViewportSize({ width: 360, height: 800 });
  expect(await cliente.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await cliente.getByRole('link', { name: 'Baixar ou apagar meus dados' }).click();
  await expect(cliente.getByRole('link', { name: 'Baixar meus dados' })).toBeVisible();
  expect((await cliente.request.get('/exportar')).status()).toBe(200);
  await desviar(cliente, { '/api/assinatura': { corpo: { cobranca: false } } });
  await cliente.goto('/treino');
  await expect(cliente.getByText('fale com o administrador do painel')).toBeVisible();
  await expect(cliente.getByRole('button', { name: 'Ir para o pagamento' })).toHaveCount(0);
  // Sem a resposta da assinatura, a saída com os próprios dados continua aberta.
  await desviar(cliente, { '/api/assinatura': { codigo: 500 } });
  await cliente.goto('/garmin');
  await expect(cliente).toHaveURL('/garmin');
  await expect(cliente.getByRole('link', { name: 'Baixar meus dados' })).toBeVisible();
  await cliente.getByRole('link', { name: 'Perfil', exact: true }).click();
  await expect(cliente).toHaveURL('/perfil');
  await expect(cliente.getByLabel('Sexo')).toBeVisible();
  await desviar(cliente, {});

  await page.getByLabel('Motivo (opcional)').fill('Pediu uma pausa');
  await page.getByRole('button', { name: 'Suspender acesso' }).click();
  await expect(page.getByRole('button', { name: 'Reativar acesso' })).toBeVisible();
  await expect(page.locator('.historico')).toContainText('Pediu uma pausa');
  // Quem estava dentro sai, e não entra de novo.
  await cliente.goto('/metas');
  await expect(cliente).toHaveURL('/entrar');
  await entrar(cliente);
  await expect(cliente.getByText('O acesso desta conta está suspenso.')).toBeVisible();

  await page.getByRole('button', { name: 'Reativar acesso' }).click();
  await expect(page.getByRole('button', { name: 'Suspender acesso' })).toBeVisible();
  await entrar(cliente);
  await expect(cliente).toHaveURL('/assinatura');

  // Renovar abre as telas na hora, sem entrar de novo.
  await cliente.getByRole('radio', { name: /^Dois esportes: / }).check();
  await cliente.getByRole('button', { name: 'Ir para o pagamento' }).click();
  await cliente.getByRole('link', { name: 'Pagar', exact: true }).click();
  await cliente.getByRole('link', { name: 'Voltar ao painel' }).click();
  await expect(cliente.getByRole('heading', { level: 1 })).toHaveText(/^Sua assinatura vai até/);
  await cliente.goto('/');
  await expect(cliente).toHaveURL('/');
  await expect(cliente.getByRole('heading', { level: 1 })).toHaveText(TELAS[0].titulo);

  // A administradora é a última a sair. O cliente apaga só o que é dele.
  const apagar = async (de: Page) => {
    await de.goto('/garmin');
    await de.getByText('Apagar tudo e recomeçar').click();
    await de.getByLabel('Para confirmar, escreva APAGAR TUDO').fill('APAGAR TUDO');
    await de.getByRole('button', { name: 'Apagar tudo' }).click();
  };
  await apagar(page);
  await expect(page.getByText('O painel ainda tem clientes')).toBeVisible();
  await apagar(cliente);
  await expect(cliente).toHaveURL('/entrar');
  await page.goto('/clientes');
  await expect(page.getByRole('row')).toHaveCount(2);
  await outro.close();
});
