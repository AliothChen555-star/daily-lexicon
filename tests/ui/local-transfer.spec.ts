import { expect, test, type Page } from '@playwright/test';

async function openTransfer(page: Page) {
  await page.goto('/#settings');
  await page.getByRole('button',{name:'局域网传送'}).click();
}

test('局域网配对拒绝无效口令，退出后不保留口令',async({page})=>{
  await openTransfer(page);
  await page.getByLabel('对方的邀请').fill('https://example.org/');
  await page.getByRole('button',{name:'生成应答'}).click();
  await expect(page.getByRole('alert')).toContainText('配对');
  await page.keyboard.press('Escape');
  await page.getByRole('button',{name:'局域网传送'}).click();
  await expect(page.getByLabel('对方的邀请')).toHaveValue('');
});

test('两个独立设备手动配对，确认后传送，接收端确认导入并能恢复',async({page,browser})=>{
  test.setTimeout(60000);
  const other = await browser.newContext({viewport:{width:354,height:734}});
  try {
    const receiver = await other.newPage();
    await page.goto('/#settings');
    const large = page.getByRole('switch',{name:'稍大的阅读文字'});
    await large.click();
    await expect(large).toHaveAttribute('aria-checked','true');
    await page.getByRole('button',{name:'局域网传送'}).click();
    await openTransfer(receiver);
    await page.getByRole('button',{name:'生成邀请'}).click();
    const offer = await page.getByLabel('本机邀请').inputValue();
    await receiver.getByLabel('对方的邀请').fill(offer);
    await receiver.getByRole('button',{name:'生成应答'}).click();
    const answer = await receiver.getByLabel('本机应答').inputValue();
    await page.getByLabel('对方的应答').fill(answer);
    await page.getByRole('button',{name:'连接设备'}).click();
    const code = await page.getByLabel('核对码').innerText({timeout:16000});
    expect(code).toMatch(/^\d{4} \d{4}$/);
    await expect(receiver.getByLabel('核对码')).toHaveText(code);
    await expect(receiver.getByText('确认导入')).toHaveCount(0);
    await page.getByRole('button',{name:'核对一致，发送备份'}).click();
    await expect(receiver.getByRole('button',{name:'确认导入'})).toBeVisible({timeout:15000});
    await expect(page.getByText('对方已收到备份，正在等待导入确认。')).toBeVisible();
    await receiver.getByRole('button',{name:'确认导入'}).click();
    await expect(receiver.getByText('备份已导入，原有档案已保留恢复副本。')).toBeVisible();
    await receiver.goto('/#settings');
    await expect(receiver.getByRole('switch',{name:'稍大的阅读文字'})).toHaveAttribute('aria-checked','true');
    await expect(receiver.getByRole('button',{name:'恢复保留的档案'})).toBeVisible();
  } finally {
    await other.close();
  }
});
