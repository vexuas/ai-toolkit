import { expect, test, vi } from 'vitest';
import { about } from './about.ts';

test('replies with the name and what the bot is for', async () => {
  const reply = vi.fn();

  await about.execute({ reply });

  expect(reply).toHaveBeenCalledWith('PROJECT_NAME: PROJECT_PURPOSE');
});
