"""Comic fake-listing Shorts: an invented classified ad with a buyer/seller chat, shown as a screen recording.

Everything on screen is invented (site name, ad text, names, dialogue). The only real material is one
licensed Wikimedia Commons car photo, credited in the description.
"""
import argparse
import asyncio
import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

import edge_tts
from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import config
from .edit import Skip, _duration, probe
from .metadata import Metadata
from .sources.base import Http
from .stories import Story
from .story_video import Photo, _download, _run_in, find_photos

log = logging.getLogger(__name__)

W, H = 1080, 1920
BUYER_VOICE = "tr-TR-EmelNeural"
SELLER_VOICE = "tr-TR-AhmetNeural"
VOICE_RATE = "+15%"
LINE_GAP = 0.3
END_HOLD = 1.8
MUSIC_VOLUME = 0.10

ARIAL = Path(r"C:\Windows\Fonts\arial.ttf")
ARIAL_BOLD = Path(r"C:\Windows\Fonts\arialbd.ttf")
ANTON = config.ROOT / "assets" / "fonts" / "Anton-Regular.ttf"

BG = (242, 243, 245)
DARK = (29, 53, 87)
YELLOW = (255, 209, 0)
TEXT = (33, 37, 41)
MUTED = (108, 117, 125)
RED = (196, 30, 58)
WHITE = (255, 255, 255)

PAD = 22
BUBBLE_LINE = 50
LABEL_H = 36
CHAT_TOP = 1370
CHAT_BOTTOM = 1890


@dataclass(frozen=True)
class Ad:
    id: str
    headline: str
    year: str
    km: str
    place: str
    price: str
    description: str
    dialogue: tuple[tuple[str, str], ...]  # ("buyer" | "seller", text)
    photo_queries: tuple[str, ...]
    must_contain: tuple[str, ...]
    max_year: int | None = None
    exclude: tuple[str, ...] = ()
    hashtags: tuple[str, ...] = ()


ADS = [
    Ad(
        id="fiat124-motor",
        headline="Motor Sesi Hediye! Satılık 1974 Fiat 124",
        year="1974", km="412.000 km", place="Bursa", price="Pazarlık yok",
        description="Hasar kaydı yok. Sadece her kapısı ayrı bir kişide.",
        dialogue=(
            ("buyer", "Merhaba, ilanı gördüm. Motor sesi neden böyle?"),
            ("seller", "O bir hediye, arabayla birlikte geliyor."),
            ("buyer", "Frenler tutuyor mu?"),
            ("seller", "Tutuyor. Sadece biraz geç tutuyor, o yüzden önceden basıyorum."),
            ("buyer", "Kalorifer çalışıyor mu?"),
            ("seller", "Isıtmıyor ama kapıyı açıp beklersen ısınıyorsun."),
            ("buyer", "Pazarlık yapabilir miyiz?"),
            ("seller", "Yapabilirsin ama pazarlık yapacak kimse kalmadı."),
        ),
        photo_queries=("Fiat 124 1974", "Fiat 124 Berlina 1970s"),
        must_contain=("124",),
        max_year=1979,
        exclude=("spider", "spyder", "abarth", "2016", "2017", "2018", "2019", "2020", "tofaş", "tofas", "murat"),
        hashtags=("#shorts", "#komik", "#satilik", "#fiat124", "#klasikaraba"),
    ),
    Ad(
        id="beetle-park-freni",
        headline="Park Freni Yerine Taş Kullanıyorum! Satılık 1971 VW Beetle",
        year="1971", km="188.000 km", place="Ankara", price="Takas olmaz, taş olur",
        description="Tek sahibi var, ama o da bir ara ayrıldı.",
        dialogue=(
            ("buyer", "Park freni çalışıyor mu?"),
            ("seller", "Yok. Yokuşta bırakıyorum, taşı da ben koyuyorum."),
            ("buyer", "Taşı kim taşıyor?"),
            ("seller", "Taş da bende, araba da. Ama taş daha sadık."),
            ("buyer", "Motor çalışıyor mu?"),
            ("seller", "Çalışıyor, sadece her sabah yeniden doğmak istemiyor."),
            ("buyer", "Kaç kilometre?"),
            ("seller", "Sayaç 1989'da bozuldu. O günden beri hep yeni sayılıyor."),
        ),
        photo_queries=("Volkswagen Beetle 1971", "VW Beetle 1970s"),
        must_contain=("beetle", "käfer", "kafer"),
        max_year=1979,
        exclude=("new beetle", "2012", "2019", "a5", "cabrio", "type 3", "type 4", "1500", "1600",
                 "notchback", "fastback", "karmann", "ghia", "transporter", "kombi", "bus"),
        hashtags=("#shorts", "#komik", "#satilik", "#vosvos", "#klasikaraba"),
    ),
    Ad(
        id="renault12-anahtar",
        headline="Her Kapı Ayrı Anahtarla Açılıyor! Satılık 1976 Renault 12",
        year="1976", km="301.000 km", place="İzmir", price="Pazarlık serbest",
        description="Hepsi çalışıyor. Hangisinin hangisi olduğunu biz de bilmiyoruz.",
        dialogue=(
            ("buyer", "Anahtar kaç tane?"),
            ("seller", "Dört kapı, üç anahtar, bir de sihirli kapı."),
            ("buyer", "Sihirli kapı ne?"),
            ("seller", "Açılıyor ama nereden açıldığını kimse bilmiyor."),
            ("buyer", "Bagaj açılıyor mu?"),
            ("seller", "Açılıyor. İçinde 1992'den kalma bir çay bardağı var, o da arabanın parçası."),
            ("buyer", "Kaç kişi sığar?"),
            ("seller", "Beş kişi. Arkadaki iki kişi dışarıdan itiyor."),
        ),
        photo_queries=("Renault 12 1976", "Renault 12 1970s"),
        must_contain=("renault 12", "r12"),
        max_year=1985,
        exclude=("megane", "clio", "kangoo", "2000", "2010"),
        hashtags=("#shorts", "#komik", "#satilik", "#renault12", "#klasikaraba"),
    ),
    Ad(
        id="lada-kis",
        headline="Kış Lastiği Yok, Kış Ruhu Var! Satılık 1980 Lada",
        year="1980", km="245.000 km", place="Kayseri", price="Fiyat sabit, sabır pazarlık",
        description="Kaporta sağlam. Sadece kapı kolu dışında her yer biraz yorgun.",
        dialogue=(
            ("buyer", "Kış lastiği var mı?"),
            ("seller", "Lastik kışı zaten biliyor, ona göre davranıyor."),
            ("buyer", "Kalorifer çalışıyor mu?"),
            ("seller", "Çalışıyor ama araba üşüdüğü için ısınmıyor."),
            ("buyer", "Kaporta sağlam mı?"),
            ("seller", "Sağlam. Sadece kapı kolu biraz gevşek, o da bana selam veriyor."),
        ),
        photo_queries=("Lada 2101 1980", "VAZ 2101 Zhiguli"),
        must_contain=("2101", "lada", "vaz", "zhiguli", "žiguli"),
        max_year=1989,
        exclude=("niva", "samara", "2110", "2112", "granta", "vesta"),
        hashtags=("#shorts", "#komik", "#satilik", "#lada", "#klasikaraba"),
    ),
    Ad(
        id="mercedes-w123-taksi",
        headline="Sayacı Emekli Oldu, Motoru Hâlâ Çalışıyor! Satılık 1982 Mercedes",
        year="1982", km="Sayaç emekli", place="İstanbul", price="Kapı açmak ücretsiz",
        description="Dizel, sağlam, mahalleye sesini duyuruyor.",
        dialogue=(
            ("buyer", "Sayaç kaç kilometre gösteriyor?"),
            ("seller", "Gösterseydi söylerdim. Sayaç da emekli oldu."),
            ("buyer", "Dizel mi?"),
            ("seller", "Dizel. Çalıştırınca mahalle uyanıyor, birkaç dakika sonra sakinleşiyor."),
            ("buyer", "Yakıt tüketimi nasıl?"),
            ("seller", "Benzin istemiyor, sadece sabır istiyor."),
        ),
        photo_queries=("Mercedes-Benz W123 1982", "Mercedes W123 240D"),
        must_contain=("w123", "w 123"),
        max_year=1986,
        exclude=("coupe", "e 500", "sport"),
        hashtags=("#shorts", "#komik", "#satilik", "#mercedes", "#klasikaraba"),
    ),
    Ad(
        id="trabant-karisim",
        headline="Benzin mi Dizel mi? Karışım Satılık 1985 Trabant",
        year="1985", km="167.000 km", place="Edirne", price="Karışım fiyatı",
        description="Yağ, benzin ve biraz sabır. Hepsi ayrı ayrı mevcut değil, karıştırılmış olarak satılır.",
        dialogue=(
            ("buyer", "Benzin mi, dizel mi?"),
            ("seller", "Karışım. Benzin, yağ ve biraz da sabır."),
            ("buyer", "Hızı nasıl?"),
            ("seller", "Kendi hızında gidiyor. Biz ona yetişiyoruz."),
            ("buyer", "Kapı açılıyor mu?"),
            ("seller", "Açılıyor. Kapanırken sesini mahalle de duyuyor."),
        ),
        photo_queries=("Trabant 601 1985", "Trabant 601 Universal"),
        must_contain=("trabant",),
        max_year=1991,
        exclude=("toy", "model car", "1:18", "1:43"),
        hashtags=("#shorts", "#komik", "#satilik", "#trabant", "#klasikaraba"),
    ),
    Ad(
        id="impala-garaj",
        headline="Garaja Giriyor, Tamponu Dışarıda Kalıyor! Satılık 1965 Impala",
        year="1965", km="98.000 km", place="Antalya", price="Garaj kapısı pazarlığa açık",
        description="Benzin çok, sürüş keyfi bedava. Yanında iki kişi de bedava geliyor.",
        dialogue=(
            ("buyer", "Garaja giriyor mu?"),
            ("seller", "Giriyor. Arka tampon dışarıda kalıyor ama mahalleye sürekli selam veriyor."),
            ("buyer", "Yakıt tüketimi nasıl?"),
            ("seller", "Çok. Ama bu arabada yolculuk bedava, sadece benzin paralı."),
            ("buyer", "Park yeri bulmak zor mu?"),
            ("seller", "Değil. Impala park eden herkes yeri ona göre değiştiriyor."),
        ),
        photo_queries=("1965 Chevrolet Impala", "Chevrolet Impala 1965 coupe"),
        must_contain=("impala",),
        max_year=1966,
        exclude=("2000", "2010", "2015", "2020", "toy", "model car"),
        hashtags=("#shorts", "#komik", "#satilik", "#impala", "#klasikaraba"),
    ),
    Ad(
        id="citroen-2cv-yumurta",
        headline="Yumurtaları Kırmadan Taşır, Beygiri Yok! Satılık 1976 Citroen 2CV",
        year="1976", km="221.000 km", place="Manisa", price="Yumurta dahil",
        description="Tavanı açılıyor, kapıyı açmak yetiyor.",
        dialogue=(
            ("buyer", "Arka koltuk nasıl?"),
            ("seller", "Var. Yumurtaları kırmadan taşımak istiyorsan ön koltuğu tercih et."),
            ("buyer", "Tavan açılıyor mu?"),
            ("seller", "Kapıyı açman yetiyor. Tavanı arabanın kendisi açıyor, sen sadece izin veriyorsun."),
            ("buyer", "Kaç beygir?"),
            ("seller", "Beygir bilmiyorum ama adında 2 CV yazıyor. Yani iki at arasında bir yerde."),
        ),
        photo_queries=("Citroen 2CV 1976", "Citroen 2CV"),
        must_contain=("2cv",),
        max_year=1990,
        exclude=("toy", "model car", "1:18", "1:43", "drawing"),
        hashtags=("#shorts", "#komik", "#satilik", "#citroen", "#klasikaraba"),
    ),
]


def by_id(ad_id: str) -> Ad:
    for ad in ADS:
        if ad.id == ad_id:
            return ad
    raise KeyError(ad_id)


_fonts: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = ARIAL_BOLD if bold else ARIAL
    if not path.exists():
        path = ANTON
    key = (str(path), size)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(str(path), size)
    return _fonts[key]


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt, max_width: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if not cur or draw.textlength(trial, font=fnt) <= max_width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _story_for_search(ad: Ad) -> Story:
    return Story(ad.id, ad.headline, "", ad.photo_queries, ad.must_contain, (),
                 ad.max_year, ad.exclude)


def base_image(photo: Path, ad: Ad) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    d.rectangle([0, 0, W, 130], fill=YELLOW)
    d.text((48, 38), "Retro İlan", font=font(56, True), fill=TEXT)
    d.text((W - 48, 52), "KURGU İLAN", font=font(30, True), fill=TEXT, anchor="ra")

    card = (40, 160, W - 40, 1290)
    d.rounded_rectangle(card, radius=28, fill=WHITE)
    pw, ph = W - 80, 620
    pic = ImageOps.fit(Image.open(photo).convert("RGB"), (pw, ph))
    mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=28, fill=255)
    img.paste(pic, (40, 160), mask)

    x, y, text_w = 80, 810, W - 160
    for line in wrap(d, ad.headline, font(48, True), text_w):
        d.text((x, y), line, font=font(48, True), fill=TEXT)
        y += 60
    y += 20
    d.text((x, y), ad.price, font=font(72, True), fill=RED)
    y += 90
    d.text((x, y), f"Yıl {ad.year}   ·   {ad.km}   ·   {ad.place}", font=font(36), fill=MUTED)
    y += 52
    for line in wrap(d, ad.description, font(32), text_w)[:3]:
        d.text((x, y), line, font=font(32), fill=TEXT)
        y += 44

    d.text((48, 1318), "Mesajlar", font=font(40, True), fill=TEXT)
    return img


def draw_chat(img: Image.Image, shown: tuple[tuple[str, str], ...]) -> None:
    d = ImageDraw.Draw(img)
    body = font(40)
    label = font(26)
    max_text = 720
    y = CHAT_BOTTOM
    for who, text in reversed(shown):
        lines = wrap(d, text, body, max_text)
        text_w = max(d.textlength(line, font=body) for line in lines)
        bw = int(text_w + 2 * PAD)
        bh = len(lines) * BUBBLE_LINE + 2 * PAD
        y -= LABEL_H + bh + 14
        if y < CHAT_TOP:
            break
        seller = who == "seller"
        x = W - 60 - bw if seller else 60
        d.text((x + bw if seller else x, y), "Satıcı" if seller else "Alıcı",
               font=label, fill=MUTED, anchor="ra" if seller else "la")
        by = y + LABEL_H
        d.rounded_rectangle([x, by, x + bw, by + bh], radius=24, fill=YELLOW if seller else WHITE)
        color = TEXT
        for i, line in enumerate(lines):
            d.text((x + PAD, by + PAD + i * BUBBLE_LINE), line, font=body, fill=color)


async def _speak(text: str, voice: str, dest: Path) -> None:
    await edge_tts.Communicate(text, voice, rate=VOICE_RATE).save(str(dest))


def speak(text: str, voice: str, dest: Path) -> None:
    asyncio.run(_speak(text, voice, dest))


def frame_durations(starts: list[float], total: float) -> list[float]:
    """State k = first k lines visible; state 0 is the bare listing before the first line."""
    n = len(starts)
    out = []
    for k in range(n + 1):
        begin = 0.0 if k == 0 else starts[k - 1]
        end = starts[k] if k < n else total
        out.append(end - begin)
    return out


def build(cfg: config.Config, ad: Ad, keep_work: bool = False) -> tuple[Path, Photo]:
    http = Http(cfg.data_dir / "cache")
    work = cfg.work_dir / f"ad_{ad.id}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)

    photo_path, credit = None, None
    for candidate in find_photos(http, _story_for_search(ad)):
        try:
            photo_path = work / "photo.jpg"
            _download(http, candidate.url, photo_path)
            credit = candidate
            break
        except Exception as err:
            log.warning("photo download failed %s: %s", candidate.page_url, err)
    if photo_path is None:
        raise Skip(f"no usable licensed photo for {ad.photo_queries}")

    lines: list[tuple[float, float, Path]] = []
    t = 0.0
    for i, (who, text) in enumerate(ad.dialogue):
        mp3 = work / f"line_{i:02d}.mp3"
        speak(text, BUYER_VOICE if who == "buyer" else SELLER_VOICE, mp3)
        dur = _duration(probe(cfg, str(mp3)))
        lines.append((t, dur, mp3))
        t += dur + LINE_GAP
    total = t - LINE_GAP + END_HOLD
    starts = [s for s, _, _ in lines]
    log.info("dialogue: %d lines, %.1fs", len(lines), total)

    base = base_image(photo_path, ad)
    durations = frame_durations(starts, total)
    concat = []
    for k, dur in enumerate(durations):
        frame = work / f"frame_{k:02d}.png"
        img = base.copy()
        draw_chat(img, ad.dialogue[:k])
        img.save(frame)
        concat.append(f"file '{frame.name}'\nduration {dur:.3f}\n")
    concat.append(f"file 'frame_{len(durations) - 1:02d}.png'\n")
    (work / "frames.txt").write_text("".join(concat), encoding="utf-8")

    inputs = ["-f", "concat", "-safe", "0", "-i", "frames.txt"]
    parts = []
    for i, (start, _, mp3) in enumerate(lines):
        inputs += ["-i", str(mp3)]
        ms = round(start * 1000)
        parts.append(f"[{i + 1}:a]adelay={ms}|{ms},aresample=48000[v{i}]")
    mix_in = "".join(f"[v{i}]" for i in range(len(lines)))
    parts.append(f"{mix_in}amix=inputs={len(lines)}:normalize=0:duration=longest[voice]")
    if cfg.music_file.exists():
        bed_idx = len(lines) + 1
        inputs += ["-stream_loop", "-1", "-i", str(cfg.music_file)]
        parts.append(f"[{bed_idx}:a]volume={MUSIC_VOLUME},atrim=0:{total:.2f},"
                     f"afade=t=out:st={total - 1.0:.2f}:d=1,aresample=48000[bed]")
        parts.append("[voice][bed]amix=inputs=2:duration=first:normalize=0,"
                     "loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    else:
        parts.append("[voice]loudnorm=I=-14:TP=-1.5:LRA=11[a]")

    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    dest = cfg.out_dir / f"ad_{ad.id}.mp4"
    args = inputs + [
        "-filter_complex", ";".join(parts),
        "-map", "0:v", "-map", "[a]", "-t", f"{total:.2f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-movflags", "+faststart", str(dest),
    ]
    res = _run_in(cfg, work, args)
    if res.returncode != 0 or not dest.exists():
        raise Skip(f"ad render failed: {res.stderr.strip()[-500:]}")
    if not keep_work:
        shutil.rmtree(work, ignore_errors=True)
    return dest, credit


def metadata(ad: Ad, credit: Photo) -> Metadata:
    licence = f"{credit.license.name}{', ' + credit.license.url if credit.license.url else ''}"
    description = (
        f"{ad.description}\n\n"
        "Bu bir kurgu ilandır: ilan ekranı, site adı, isimler ve konuşmalar uydurmadır.\n\n"
        f"Fotoğraf: {credit.title} by {credit.author} ({licence}) {credit.page_url}\n\n"
        "Seslendirme yapay zekâ ile üretilmiştir.\n\n"
        + " ".join(ad.hashtags)
    )
    tags = ["komik ilan", "satılık", "klasik araba", "eski araba", "komik", "sahibinden tarzı",
            "shorts", "classic cars", "funny ads"]
    return Metadata(ad.headline[:100], description[:4900], tags, language="tr")


def main() -> None:
    parser = argparse.ArgumentParser(description="Render one fake-listing ad Short without uploading.")
    parser.add_argument("--id", required=True)
    parser.add_argument("--keep-work", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    cfg = config.load()
    ad = by_id(args.id)
    dest, credit = build(cfg, ad, keep_work=args.keep_work)
    meta = metadata(ad, credit)
    print(f"VIDEO: {dest}")
    print(f"TITLE: {meta.title}")
    print(meta.description)


if __name__ == "__main__":
    main()
