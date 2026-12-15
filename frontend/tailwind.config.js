/** @type {import('tailwindcss').Config} */
// 참고 디자인 토큰: 테라코타 포인트색 + 회청색 중립색, 글꼴은 맑은 고딕(없으면 나눔고딕)
// 화면 코드의 blue-* 클래스를 포인트색 팔레트로 바꿔 전체 화면이 같은 색 체계를 쓰게 한다.
const accent = {
  50: '#FBF3EE',
  100: '#F5E4D8',
  200: '#EBC6AE',
  300: '#DDA07D',
  400: '#CC7A4F',
  500: '#C2683A',
  600: '#B85C2C',
  700: '#9C4A21',
  800: '#7E3B1A',
  900: '#64301A',
  950: '#3A1B0E',
}

export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        blue: accent,
        accent,
        info: { DEFAULT: '#2F6FA8', soft: '#E4EEF7' },
        slate: {
          50: '#F6F8FA',
          100: '#EEF1F5',
          200: '#D6DCE4',
          300: '#B9C2CE',
          400: '#8994A3',
          500: '#5B6675',
          600: '#46515F',
          700: '#333D49',
          800: '#17212B',
          900: '#111921',
        },
      },
      fontFamily: {
        // 맑은 고딕(Windows 기본) 우선, 없으면 나눔고딕
        sans: ['"Malgun Gothic"', '"맑은 고딕"', '"Nanum Gothic"', 'NanumGothic', '"나눔고딕"', 'sans-serif'],
        // 코드·숫자도 같은 글꼴 (자릿수 정렬은 index.css 의 tabular-nums)
        mono: ['"Malgun Gothic"', '"맑은 고딕"', '"Nanum Gothic"', 'NanumGothic', '"나눔고딕"', 'sans-serif'],
      },
      boxShadow: {
        sm: '0 1px 2px rgba(23,33,43,0.06)',
        md: '0 4px 16px rgba(23,33,43,0.10)',
        lg: '0 12px 32px rgba(23,33,43,0.16)',
      },
    },
  },
  plugins: [],
}
