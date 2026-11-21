import type { Config } from 'tailwindcss';
const config: Config = { content: ['./src/**/*.{js,ts,jsx,tsx,mdx}'], theme: { extend: { colors: { ink:'#0B1021', panel:'#151E3F', accent:'#3B82F6', compliant:'#10B981', warning:'#F59E0B', alert:'#EF4444', copy:'#E2E8F0' } } }, plugins: [] };
export default config;
