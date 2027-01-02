const config = {
  plugins: {
    "@tailwindcss/postcss": {},
    // Browsers from before 2022 skip everything inside @layer, and showed the page as plain text
    "@csstools/postcss-cascade-layers": {},
  },
};

export default config;
