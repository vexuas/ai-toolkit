import { SlashCommandBuilder, type ChatInputCommandInteraction } from 'discord.js';

export const about = {
  data: new SlashCommandBuilder().setName('about').setDescription('What this bot is for'),
  async execute(interaction: Pick<ChatInputCommandInteraction, 'reply'>) {
    await interaction.reply('PROJECT_NAME: PROJECT_PURPOSE');
  },
};
