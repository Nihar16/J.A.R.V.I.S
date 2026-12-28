/* J.A.R.V.I.S live cameras on the 3D Earth (js/earth.js).
 * Only cameras whose owners stream them publicly on YouTube for anyone to watch, shown through
 * YouTube's own player, so the owner keeps their views, ads and credit. Nothing is recorded or saved.
 *
 * A live stream's YouTube id can change when its owner restarts the stream. If a window says the
 * video is unavailable, open the page under "from" (the "Find it" link in the window), copy the id from
 * the address of the live video there (the part after watch?v=) and put it in yt below.
 *
 * Add your own: name, where (shown under the picture), lat and lon in degrees (north and east are
 * positive), yt = the YouTube video id, and from = a page where the owner shows it (or a search for it). */
window.CAMS = [
  { name: 'Town Square', where: 'Jackson Hole, Wyoming, USA', lat: 43.4799, lon: -110.7624, yt: '1EiC9bvVGnk', from: 'https://www.youtube.com/@Seejh/streams' },
  { name: 'Times Square', where: 'New York City, USA', lat: 40.7580, lon: -73.9855, yt: 'KHy_n-EMWY8', from: 'https://www.youtube.com/results?search_query=earthcam+times+square+live' },
  { name: 'Bald eagle nest', where: 'Decorah, Iowa, USA', lat: 43.3033, lon: -91.7857, yt: 'IVmL3diwJuw', from: 'https://explore.org/livecams/bald-eagles/decorah-eagles-north-nest' },
  { name: 'Northern lights', where: 'Troms\u00f8, Norway', lat: 69.6492, lon: 18.9553, yt: 'jnOzc1or-oE', from: 'https://www.youtube.com/results?search_query=troms%C3%B8+northern+lights+live' },
  { name: 'Rialto Bridge', where: 'Venice, Italy', lat: 45.4380, lon: 12.3359, yt: 'nviU2HYj-Jc', from: 'https://www.youtube.com/@ILoveYouVenice/streams' },
  { name: 'Galata and Maiden\u2019s Tower', where: 'Istanbul, T\u00fcrkiye', lat: 41.0256, lon: 28.9741, yt: 'MJNan51FocA', from: 'https://www.youtube.com/results?search_query=istanbul+galata+live+cam' },
  { name: 'Desert waterhole', where: 'Namib Desert, Namibia', lat: -24.15, lon: 15.90, yt: 'ydYDqZQpim8', from: 'https://www.youtube.com/NamibiaCam/streams' },
  { name: 'Elephant waterhole', where: 'Tembe Elephant Park, South Africa', lat: -27.03, lon: 32.42, yt: 'VUJbDTIYlM4', from: 'https://explore.org/livecams/africam/tembe-elephant-park' },
  { name: 'Shibuya Crossing', where: 'Tokyo, Japan', lat: 35.6595, lon: 139.7005, yt: '8H3nRCFVR6Y', from: 'https://www.youtube.com/results?search_query=shibuya+scramble+crossing+live+ANN' }
];
