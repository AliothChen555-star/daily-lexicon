import { test, expect } from '@playwright/test';
test.use({baseURL:'http://127.0.0.1:34176'});

test('点选词卡保留焦点，不重复加载目录', async ({page}) => {
  const requests: string[] = [];
  page.on('request', request => {
    if (new URL(request.url()).pathname === '/api/entries') requests.push(request.url());
  });
  await page.goto('/');
  await page.getByLabel('搜索单词或释义').fill('see');
  const entry = page.getByRole('button', {name:/^see 基础 \//});
  await expect(entry).toBeVisible();
  const pages = requests.length;
  await entry.click();
  await expect(page.getByRole('heading', {name:'see', exact:true})).toBeVisible();
  expect(requests).toHaveLength(pages);
  await expect(entry).toHaveAttribute('aria-pressed','true');
  await expect(entry).toBeFocused();
});

test('校审网络重试沿用提交标识，修改意见后换用新标识', async ({page}) => {
  const attempts: Array<{requestId:string, previousReviewAt:string|null}> = [];
  await page.route('**/api/reviews', async route => {
    attempts.push(route.request().postDataJSON());
    await route.fulfill({status:503, json:{error:'隔离测试模拟网络中断'}});
  });
  await page.goto('/');
  await page.getByLabel('搜索单词或释义').fill('see');
  await page.getByRole('button', {name:/^see 基础 \//}).click();
  await page.getByLabel('校审署名').fill('isolated-ui-retry');
  const evidence = page.getByLabel('核对依据或修改意见');
  await evidence.fill('隔离网络测试，模拟第一次意见。');
  const submit = page.getByRole('button', {name:'记录需要修改'});
  await submit.click();
  await expect(page.getByRole('status')).toContainText('隔离测试模拟网络中断');
  await submit.click();
  await expect(submit).toBeEnabled();
  await evidence.fill('隔离网络测试，模拟第二次意见。');
  await submit.click();
  await expect(submit).toBeEnabled();
  expect(attempts).toHaveLength(3);
  expect(attempts[0].requestId).toBeTruthy();
  expect(attempts[0]).toHaveProperty('previousReviewAt');
  expect(attempts[0].requestId).toBe(attempts[1].requestId);
  expect(attempts[0].requestId).not.toBe(attempts[2].requestId);
});
