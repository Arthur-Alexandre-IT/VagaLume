import { createTheme, type MantineColorsTuple } from '@mantine/core'

// Âmbar "vagalume": tom quente de bioluminescência sobre fundo escuro
const firefly: MantineColorsTuple = [
  '#fff8e1',
  '#ffefcc',
  '#ffdd9b',
  '#ffca64',
  '#ffba38',
  '#ffb01b',
  '#ffab09',
  '#e39500',
  '#ca8500',
  '#af7100',
]

export const theme = createTheme({
  primaryColor: 'firefly',
  colors: { firefly },
  defaultRadius: 'md',
  fontFamily:
    'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", sans-serif',
  headings: { fontWeight: '700' },
})
