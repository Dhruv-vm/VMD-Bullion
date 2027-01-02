/*
 * What the page wears on a festival: a greeting as it opens, a banner under the rate and a wish on the shared picture.
 * It all comes and goes by itself, by the date in India.
 * Dates for 2027: the Tamil Nadu government's list (G.O. 613 of 6 October 2026) where the day is on it, otherwise the panchang.
 * Most of these move every year, so add the next year's days each December. Pictures are in public/festivals, and the New Year one has the year in it.
 */

export interface Festival {
  /** First and last day it shows, in India. */
  from: string;
  to: string;
  /** Used in "Due to Pongal, this is yesterday's rate." */
  name: string;
  wish: string;
  line: string;
  /** Set when the line is in Tamil, so phones pick the right letters and screen readers the right voice. */
  lang?: "ta";
  picture: string;
  /** A wider drawing for large screens, where nothing at its left gets cut. */
  wide?: string;
  background: string;
  ink: "ivory" | "maroon";
}

const day = (from: string, to: string, name: string, wish: string, line: string, picture: string, background: string, ink: Festival["ink"] = "ivory", lang?: "ta", wide?: string): Festival => ({ from, to, name, wish, line, picture, background, ink, lang, wide });

export const FESTIVALS: Festival[] = [
  day("2027-01-01", "2027-01-01", "New Year’s Day", "Happy New Year", "May this one shine for you.", "new-year", "#2B0A16"),
  day("2027-01-15", "2027-01-17", "Pongal", "Happy Pongal", "இனிய பொங்கல் நல்வாழ்த்துகள்", "pongal", "#B93A17", "ivory", "ta"),
  day("2027-01-22", "2027-01-22", "Thai Poosam", "Happy Thai Poosam", "Strength and courage to you.", "thai-poosam", "#0E4D52"),
  day("2027-01-26", "2027-01-26", "Republic Day", "Happy Republic Day", "Proud of every one of us.", "republic-day", "#FFF8EA", "maroon"),
  day("2027-02-11", "2027-02-11", "Vasant Panchami", "Happy Vasant Panchami", "May your learning always grow.", "vasant-panchami", "#F6BE3B", "maroon"),
  day("2027-03-06", "2027-03-06", "Maha Shivaratri", "Happy Maha Shivaratri", "Om Namah Shivaya", "maha-shivaratri", "#1A1C4B"),
  day("2027-03-21", "2027-03-22", "Holi", "Happy Holi", "May your year be full of colour.", "holi", "#FFF8EA", "maroon"),
  day("2027-04-07", "2027-04-07", "Ugadi", "Happy Ugadi", "Sweet, sour and all in between.", "ugadi", "#1D6B3C"),
  day("2027-04-14", "2027-04-14", "Tamil New Year", "Happy Tamil New Year", "இனிய தமிழ்ப் புத்தாண்டு நல்வாழ்த்துகள்", "tamil-new-year", "#0D5E63", "ivory", "ta"),
  day("2027-04-15", "2027-04-15", "Rama Navami", "Happy Rama Navami", "Peace and courage to every home.", "rama-navami", "#B8400C"),
  day("2027-05-08", "2027-05-09", "Akshaya Tritiya", "Happy Akshaya Tritiya", "May all you begin today grow.", "akshaya-tritiya", "#6E1230"),
  day("2027-07-05", "2027-07-05", "Rath Yatra", "Happy Rath Yatra", "May every road lead you home.", "rath-yatra", "#0B5C6E", "ivory", undefined, "rath-yatra-wide"),
  day("2027-08-13", "2027-08-13", "Varalakshmi Vratam", "Happy Varalakshmi Vratam", "May Lakshmi bless your home.", "varalakshmi", "#A3174F"),
  day("2027-08-15", "2027-08-15", "Independence Day", "Happy Independence Day", "Fly high, India.", "independence-day", "#154A86"),
  day("2027-08-17", "2027-08-17", "Raksha Bandhan", "Happy Raksha Bandhan", "One thread, a lifetime of care.", "raksha-bandhan", "#7A1F6B"),
  day("2027-08-25", "2027-08-25", "Krishna Jayanthi", "Happy Krishna Jayanthi", "Joy and music to your home.", "krishna-jayanthi", "#0F4C75"),
  day("2027-09-04", "2027-09-04", "Vinayagar Chaturthi", "Happy Vinayagar Chaturthi", "May every new start go well.", "vinayagar-chaturthi", "#0E6B4B"),
  day("2027-09-12", "2027-09-12", "Onam", "Happy Onam", "Flowers, feasts and family.", "onam", "#FFF8EA", "maroon"),
  day("2027-10-02", "2027-10-02", "Gandhi Jayanti", "Gandhi Jayanti", "Remembering Bapu today.", "gandhi-jayanti", "#EFE3CC", "maroon"),
  day("2027-10-08", "2027-10-08", "Ayudha Puja", "Happy Ayudha Puja", "Thanks to every tool and hand.", "ayudha-puja", "#8A1C1C"),
  day("2027-10-09", "2027-10-09", "Vijayadashami", "Happy Vijayadashami", "And a very happy Dussehra.", "vijayadashami", "#7B1E4F"),
  day("2027-10-27", "2027-10-27", "Dhanteras", "Happy Dhanteras", "May your home never run short.", "dhanteras", "#4A0D3A"),
  day("2027-10-28", "2027-10-29", "Deepavali", "Happy Deepavali", "இனிய தீபாவளி நல்வாழ்த்துகள்", "deepavali", "#240A45", "ivory", "ta"),
  day("2027-12-11", "2027-12-12", "Karthigai Deepam", "Happy Karthigai Deepam", "Light a lamp, light a home.", "karthigai-deepam", "#2A1038"),
];

/** The festival's band for the shared picture, made ready beside the drawings. */
export const cardFile = (festival: Festival): string => `/festivals/${festival.name.toLowerCase().replaceAll("’", "").replace(/[^a-z]+/g, "-")}.card`;

export function festivalOn(now: number): Festival | null {
  const today = new Date(now).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
  return FESTIVALS.find((f) => f.from <= today && today <= f.to) ?? null;
}
