import { Client, Events, GatewayIntentBits } from 'discord.js';
import { about } from './commands/about.ts';

const token = process.env.DISCORD_TOKEN;
if (!token) {
  console.error('DISCORD_TOKEN is missing. Copy .env.example to .env and add the bot token.');
  process.exit(1);
}

const client = new Client({ intents: [GatewayIntentBits.Guilds] });

client.once(Events.ClientReady, async (readyClient) => {
  await readyClient.application.commands.create(about.data);
  console.log(`Logged in as ${readyClient.user.tag}`);
});

client.on(Events.InteractionCreate, async (interaction) => {
  if (interaction.isChatInputCommand() && interaction.commandName === about.data.name) {
    await about.execute(interaction);
  }
});

// Without this, one failed reply stops the whole bot.
client.on(Events.Error, (error) => {
  console.error(error);
});

await client.login(token);
