import type { Metadata } from 'next';
import { Manrope, JetBrains_Mono } from 'next/font/google';
import './globals.css';
import { AppShell } from '@/components/app-shell';
const manrope = Manrope({ subsets:['latin'], variable:'--font-manrope' });
const mono = JetBrains_Mono({ subsets:['latin'], variable:'--font-mono' });
export const metadata: Metadata = { title:'Sentinel | Trading Surveillance', description:'PostgreSQL-enforced algorithmic trading and wash-trade surveillance console.' };
export default function RootLayout({children}:{children:React.ReactNode}) { return <html lang="en"><body className={`${manrope.variable} ${mono.variable}`}><AppShell>{children}</AppShell></body></html>; }
