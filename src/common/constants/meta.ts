import { Metadata } from 'next';

export const meta: Metadata = {
  metadataBase: new URL('https://explorer.juiceofbtc.com/'),
  title: 'Juice net Explorer',
  description:
    'Explore Juice net, the Juice layer on Stacks. See blocks, transactions, deposits and accounts in real time.',
  appleWebApp: {
    capable: true,
    statusBarStyle: 'default',
  },
  openGraph: {
    title: 'Juice net Explorer',
    type: 'website',
    siteName: 'explorer.juiceofbtc.com',
    description: 'Explore blocks, transactions, deposits and accounts on Juice net.',
    images: '/juice/juice-logo-512.png',
  },
  twitter: {
    card: 'summary',
    images: '/juice/juice-logo-512.png',
  },
  icons: {
    icon: {
      type: 'image/svg+xml',
      url: '/juice/juice-logo.svg',
    },
  },
};
