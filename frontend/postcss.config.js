import fontScale from './postcss-font-scale.js'

export default {
  plugins: [(await import('tailwindcss')).default, fontScale(), (await import('autoprefixer')).default],
}
