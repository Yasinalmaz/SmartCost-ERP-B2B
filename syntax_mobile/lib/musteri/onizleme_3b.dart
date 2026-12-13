import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../api.dart';
import '../tema.dart';
import 'onizleme_3b_stub.dart' if (dart.library.js_interop) 'onizleme_3b_web.dart';

/// Ürün ya da sepet için 3B önizleme.
/// Web'de: backend'in sunduğu three.js görüntüleyicisi (backend/web3d/onizleme.html) – gerçekçi malzemeler, gölgeler,
/// parça parça açılış animasyonu, sürükle-döndür, otomatik dönüş ve yatak katmanlarını ayıran "iç yapı" animasyonu.
/// Diğer platformlarda (ya da görüntüleyici açılamazsa) aşağıdaki çizim tabanlı önizleme kullanılır.
class Onizleme3B extends StatelessWidget {
  const Onizleme3B({super.key, required this.veri, this.yukseklik = 240, this.baslik});
  final Map<String, dynamic> veri;
  final double yukseklik;
  final String? baslik;

  @override
  Widget build(BuildContext context) {
    final paket = base64Url.encode(utf8.encode(jsonEncode({'v': veri, 'baslik': baslik})));
    final web = webOnizleme('$apiAdresi/3b/onizleme.html#$paket');
    return ClipRRect(
      borderRadius: BorderRadius.circular(14),
      child: SizedBox(
        height: yukseklik,
        child: web ?? _CizimOnizleme(veri: veri, yukseklik: yukseklik, baslik: baslik),
      ),
    );
  }
}

/// Ürün ya da sepet için döndürülebilir 3B önizleme (ek paket gerektirmez; perspektif izdüşüm + ressam algoritması).
/// [veri] sunucudaki asistanın ürettiği tarif: {tur: yatak|baza|baslik|set|ped|alez|carsaf|yorgan|nevresim|pike|yastik|sahne,
/// en, boy, yukseklik, renk, katmanlar, parcalar...}. Ölçüler santimetredir.
class _CizimOnizleme extends StatefulWidget {
  const _CizimOnizleme({required this.veri, this.yukseklik = 240, this.baslik});
  final Map<String, dynamic> veri;
  final double yukseklik;
  final String? baslik;

  @override
  State<_CizimOnizleme> createState() => _Onizleme3BState();
}

class _Onizleme3BState extends State<_CizimOnizleme> with SingleTickerProviderStateMixin {
  late final AnimationController _donus =
      AnimationController(vsync: this, duration: const Duration(seconds: 14))..repeat();
  double _aciKaydirma = 0;
  double _egim = 0.48;
  bool _elle = false;
  bool _katmanlar = false;
  double _sonDeger = 0;

  bool get _katmanVar {
    final tur = widget.veri['tur'];
    if (tur == 'yatak' || tur == 'set') return true;
    final p = widget.veri['parcalar'];
    return tur == 'sahne' && p is Map && p['yatak'] is Map && (p['yatak'] as Map)['katmanlar'] is List;
  }

  @override
  void dispose() {
    _donus.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(14),
      child: Container(
        height: widget.yukseklik,
        decoration: const BoxDecoration(
          gradient: LinearGradient(
              colors: [Color(0xFF1E2C4F), lacivert], begin: Alignment.topCenter, end: Alignment.bottomCenter),
        ),
        child: Stack(children: [
          Positioned.fill(
            child: GestureDetector(
              onPanStart: (_) => setState(() {
                _elle = true;
                _sonDeger = _donus.value;
                _donus.stop();
              }),
              onPanUpdate: (d) => setState(() {
                _aciKaydirma += d.delta.dx * 0.01;
                _egim = (_egim + d.delta.dy * 0.004).clamp(0.12, 1.25);
              }),
              onPanEnd: (_) => setState(() {
                _elle = false;
                _donus.forward(from: _sonDeger).whenComplete(() {
                  if (mounted && !_elle) _donus.repeat();
                });
              }),
              child: AnimatedBuilder(
                animation: _donus,
                builder: (context, _) => CustomPaint(
                  painter: _SahneBoyaci(
                    kutular: _Kurucu(widget.veri, _katmanlar).kur(),
                    aci: 0.75 + 0.75 * math.sin(_donus.value * 2 * math.pi) + _aciKaydirma,
                    egim: _egim,
                    olcu: _olcuMetni(widget.veri),
                  ),
                ),
              ),
            ),
          ),
          Positioned(
            left: 12,
            top: 10,
            right: 12,
            child: Row(children: [
              const Icon(Icons.view_in_ar, color: vurgu, size: 16),
              const SizedBox(width: 6),
              Expanded(
                child: Text(widget.baslik ?? '3B önizleme',
                    style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 12.5),
                    overflow: TextOverflow.ellipsis),
              ),
              if (_katmanVar)
                InkWell(
                  onTap: () => setState(() => _katmanlar = !_katmanlar),
                  borderRadius: BorderRadius.circular(20),
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                    decoration: BoxDecoration(
                      color: _katmanlar ? vurgu : Colors.white.withValues(alpha: 0.10),
                      borderRadius: BorderRadius.circular(20),
                    ),
                    child: Text(_katmanlar ? 'Katmanlar açık' : 'İç yapıyı göster',
                        style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w600)),
                  ),
                ),
            ]),
          ),
          Positioned(
            left: 12,
            bottom: 8,
            child: Text('Sürükleyerek döndürün',
                style: TextStyle(color: Colors.white.withValues(alpha: 0.45), fontSize: 10.5)),
          ),
        ]),
      ),
    );
  }

  static String _olcuMetni(Map<String, dynamic> v) {
    final en = (v['en'] as num?)?.round();
    final boy = (v['boy'] as num?)?.round();
    if (en == null || boy == null) return '';
    if (v['tur'] == 'baslik') return 'Genişlik $en cm';
    return '$en × $boy cm';
  }
}

// ============================================================================ geometri
class _Kutu {
  _Kutu(this.x0, this.y0, this.z0, this.x1, this.y1, this.z1, this.renk,
      {this.desen, this.desenRenk, this.etiket, this.saydam = false, this.one = 0});
  final double x0, y0, z0, x1, y1, z1;
  final Color renk;
  final String? desen; // yay | kapitone | waffle | cizgili | serit | daire | karo | kapak
  final Color? desenRenk;
  final String? etiket;
  final bool saydam;
  final double one; // ressam algoritmasında öne alma payı (cm): başlığın ön yüz parçaları gibi
}

Color _renk(Object? hex, [Color varsayilan = const Color(0xFFE5E7EB)]) {
  if (hex is! String || !hex.startsWith('#') || hex.length != 7) return varsayilan;
  return Color(int.parse('FF${hex.substring(1)}', radix: 16));
}

Color _ac(Color c, double t) => Color.lerp(c, Colors.white, t)!;
Color _koy(Color c, double t) => Color.lerp(c, Colors.black, t)!;
double _sayi(Object? v, double varsayilan) => (v as num?)?.toDouble() ?? varsayilan;
Map<String, dynamic> _harita(Object? v) => v is Map ? v.cast<String, dynamic>() : <String, dynamic>{};

/// Sunucudan gelen tarifi kutulara çevirir. x: genişlik, z: boy (+ ayak ucu), y: yukarı. Ölçüler cm.
/// Her ürün kendi tarifini taşır: yatak katmanları, baza ayak tipi/yüksekliği, başlık stili, yastık formu, desenler...
class _Kurucu {
  _Kurucu(this.v, this.katmanlar)
      : en = _sayi(v['en'], 160),
        boy = _sayi(v['boy'], 200);
  final Map<String, dynamic> v;
  final bool katmanlar;
  final List<_Kutu> k = [];
  double en;
  double boy;

  List<_Kutu> kur() {
    final tur = v['tur'];
    switch (tur) {
      case 'yatak':
        _yatak(v, 0);
      case 'baza':
        _baza(v);
      case 'baslik':
        _hayalet(0);
        _baslik(v);
      case 'set':
        {
          final ust = _baza({
            'renk': v['renk'],
            'havuzlu': v['havuzlu'],
            'ayak': v['ayak'],
            'yukseklik': v['baza_yukseklik'] ?? 35,
            'biye': v['biye'],
          });
          _yatak({'katmanlar': v['katmanlar'], 'yukseklik': v['yatak_yukseklik'] ?? 26}, ust);
          _baslik({'renk': v['renk'], 'stil': v['stil'], 'yukseklik': v['baslik_yukseklik'] ?? 120, 'biye': v['biye']});
        }
      case 'ped':
        _hayalet(0);
        _kutu(-en / 2, 21, -boy / 2, en / 2, 21 + _sayi(v['yukseklik'], 5), boy / 2, _renk(v['renk']), desen: 'kapitone');
      case 'alez':
        _hayalet(0);
        _alez(v, 21);
      case 'carsaf':
        _hayalet(0);
        _carsaf(v, 21);
      case 'yorgan' || 'nevresim' || 'pike':
        {
          en = math.max(80.0, en - 40);
          boy = math.min(boy, 200.0);
          _hayalet(0);
          _ortu(v, 21);
          if (tur == 'nevresim' || v['ek'] == 'kilif') {
            _yastiklar({
              'stil': 'standart',
              'yukseklik': 13,
              'renk': v['renk'],
              'desen': v['desen'],
              'desen_renk': v['desen_renk'],
            }, en > 120 ? 2 : 1, 21 + _sayi(v['yukseklik'], 4));
          }
        }
      case 'yastik' || 'kilif' || 'yastik_alez':
        _yastik(v, -35, 0, -25);
      case 'sahne':
        _sahne(_harita(v['parcalar']));
      default:
        _hayalet(0);
    }
    return k;
  }

  void _kutu(double x0, double y0, double z0, double x1, double y1, double z1, Color r,
          {String? desen, Color? desenRenk, String? etiket, bool saydam = false, double one = 0}) =>
      k.add(_Kutu(x0, y0, z0, x1, y1, z1, r, desen: desen, desenRenk: desenRenk, etiket: etiket, saydam: saydam, one: one));

  void _hayalet(double taban, [double h = 21]) =>
      _kutu(-en / 2, taban, -boy / 2, en / 2, taban + h, boy / 2, const Color(0xFFCBD5E1), saydam: true);

  // ---------------------------------------------------------------- yatak
  double _yatak(Map<String, dynamic> y, double taban) {
    final ks = (y['katmanlar'] as List<dynamic>?)?.whereType<Map>().map((e) => e.cast<String, dynamic>()).toList();
    if (ks == null || ks.isEmpty) {
      final h = _sayi(y['yukseklik'], 26);
      _kutu(-en / 2, taban, -boy / 2, en / 2, taban + h, boy / 2, _renk(y['renk'], const Color(0xFFEDE9DF)), desen: 'kapitone');
      return taban + h;
    }
    var yy = taban;
    final bosluk = katmanlar ? 7.0 : 0.0;
    for (var i = ks.length - 1; i >= 0; i--) {
      final kat = ks[i];
      final h = _sayi(kat['cm'], 2);
      final ad = '${kat['ad']}';
      final kucuk = ad.toLowerCase();
      _kutu(-en / 2, yy, -boy / 2, en / 2, yy + h, boy / 2, _renk(kat['renk']),
          desen: kucuk.contains('yay') || kucuk.contains('somya') ? 'yay' : (i == 0 ? 'kapitone' : null),
          etiket: katmanlar ? '$ad · ${h.round()} cm' : null);
      yy += h + bosluk;
    }
    return yy - bosluk;
  }

  // ---------------------------------------------------------------- baza
  double _baza(Map<String, dynamic> o) {
    final r = _renk(o['renk'], const Color(0xFF6B7280));
    final h = _sayi(o['yukseklik'], 35);
    final ayak = (o['ayak'] as String?) ?? 'plastik';
    final ah = switch (ayak) { 'ahsap' => 9.0, 'metal' => 8.0, 'gizli' => 3.0, _ => 4.0 };
    if (ayak == 'gizli') {
      _kutu(-en / 2 + 10, 0, -boy / 2 + 10, en / 2 - 10, ah, boy / 2 - 10, const Color(0xFF111827));
    } else {
      final ar = switch (ayak) {
        'ahsap' => const Color(0xFF8B5A2B),
        'metal' => const Color(0xFF9CA3AF),
        _ => const Color(0xFF1F2937)
      };
      final w = switch (ayak) { 'ahsap' => 2.5, 'metal' => 1.5, _ => 3.0 };
      for (final sx in [-1, 1]) {
        for (final sz in [-1, 1]) {
          final x = sx * (en / 2 - 9), z = sz * (boy / 2 - 9);
          _kutu(x - w, 0, z - w, x + w, ah, z + w, ar);
        }
      }
    }
    final govde = h - 4;
    final parcalar = o['iki_parca'] == true ? [(-boy / 2, -0.4), (0.4, boy / 2)] : [(-boy / 2, boy / 2)];
    for (final (z0, z1) in parcalar) {
      _kutu(-en / 2, ah, z0, en / 2, govde, z1, r);
      if (o['biye'] == true) _kutu(-en / 2 - 0.4, govde - 1.2, z0 - 0.4, en / 2 + 0.4, govde, z1 + 0.4, _ac(r, 0.55));
      _kutu(-en / 2, govde, z0, en / 2, h, z1, _ac(r, 0.18), desen: o['havuzlu'] == true ? 'kapak' : null);
    }
    return h;
  }

  // ---------------------------------------------------------------- başlık
  void _on(double x0, double y0, double z0, double x1, double y1, double z1, Color r, {double one = 12}) =>
      _kutu(x0, y0, z0, x1, y1, z1, r, one: one);

  void _baslik(Map<String, dynamic> o) {
    final r = _renk(o['renk'], const Color(0xFF6B7280));
    final h = _sayi(o['yukseklik'], 120);
    final st = (o['stil'] as String?) ?? 'duz';
    final biye = o['biye'] == true;
    final z = -boy / 2, g = en + 10, acik = _ac(r, 0.12), koyu = _koy(r, 0.25), on = z - 1;
    final govde = st == 'cerceveli' ? koyu : r;
    if (st == 'yuvarlak') {
      _kutu(-g / 2, 0, z - 9, g / 2, h - 14, on, govde);
      _kutu(-g / 2 + 10, h - 14, z - 9, g / 2 - 10, h - 6, on, govde);
      _kutu(-g / 2 + 26, h - 6, z - 9, g / 2 - 26, h, on, govde);
    } else {
      _kutu(-g / 2, 0, z - 9, g / 2, h, on, govde);
    }
    const alt = 40.0;
    final ust = h - 6;
    if (biye && st != 'kanatli') _on(-g / 2 + 3, alt - 1, on, g / 2 - 3, ust + 1, on + 1.5, _ac(r, 0.6));
    switch (st) {
      case 'duz' || 'yuvarlak':
        _on(-g / 2 + 4, alt, on, g / 2 - 4, ust - (st == 'yuvarlak' ? 8 : 0), on + 4, acik);
      case 'cerceveli':
        _on(-g / 2 + 8, alt + 4, on, g / 2 - 8, ust - 4, on + 4, _ac(r, 0.25));
      case 'panel3':
        {
          final p = g / 3;
          for (var i = 0; i < 3; i++) {
            final x0 = -g / 2 + i * p + 2;
            _on(x0, alt, on, x0 + p - 4, ust, on + 4, acik);
          }
        }
      case 'dikey_serit':
        {
          final n = math.max(5, g ~/ 20);
          final p = (g - 8) / n;
          for (var i = 0; i < n; i++) {
            final x0 = -g / 2 + 4 + i * p;
            _on(x0 + 0.6, alt, on, x0 + p - 0.6, ust, on + 4, acik);
          }
        }
      case 'yatay_serit':
        {
          final n = math.max(4, (ust - alt) ~/ 13);
          final p = (ust - alt) / n;
          for (var i = 0; i < n; i++) {
            final y0 = alt + i * p;
            _on(-g / 2 + 4, y0 + 0.6, on, g / 2 - 4, y0 + p - 0.6, on + 4, acik);
          }
        }
      case 'kapitone':
        {
          _on(-g / 2 + 4, alt, on, g / 2 - 4, ust, on + 4, acik);
          final nx = math.max(4, g ~/ 18), ny = math.max(3, (ust - alt) ~/ 16);
          for (var i = 1; i < nx; i++) {
            for (var j = 1; j < ny; j++) {
              final x = -g / 2 + 4 + i * (g - 8) / nx + (j.isOdd ? (g - 8) / nx / 2 : 0);
              if (x > g / 2 - 6) continue;
              final y = alt + j * (ust - alt) / ny;
              _on(x - 0.9, y - 0.9, on + 4, x + 0.9, y + 0.9, on + 4.8, koyu, one: 40);
            }
          }
        }
      case 'kanatli':
        {
          _on(-g / 2 + 4, alt, on, g / 2 - 4, ust, on + 4, acik);
          for (final sx in [-1.0, 1.0]) {
            final x0 = sx * (g / 2 + 2), x1 = x0 - sx * 12;
            _on(math.min(x0, x1), 0, z - 9, math.max(x0, x1), h - 8, z + 26, r);
            if (biye) _on(math.min(x0, x1) - 0.3, h - 9, z - 9.3, math.max(x0, x1) + 0.3, h - 8, z + 26.3, _ac(r, 0.6));
          }
        }
    }
  }

  // ---------------------------------------------------------------- tekstiller
  (String?, Color?) _desen(Map<String, dynamic> o) =>
      (o['desen'] as String?, o['desen_renk'] is String ? _renk(o['desen_renk']) : null);

  void _ortu(Map<String, dynamic> o, double ust) {
    final r = _renk(o['renk']);
    final (d, dr) = _desen(o);
    final kal = _sayi(o['yukseklik'], 4);
    final tur = o['tur'];
    final e = en, b = boy;
    final z0 = -b / 2 + b * (tur == 'pike' ? 0.22 : 0.30);
    if (o['ek'] == 'iki_kat') {
      _kutu(-e / 2 - 12, ust, z0, e / 2 + 12, ust + kal / 2, b / 2 + 10, _koy(r, 0.06), desen: d, desenRenk: dr);
      _kutu(-e / 2 - 10, ust + kal / 2, z0 + 4, e / 2 + 10, ust + kal, b / 2 + 8, r, desen: d, desenRenk: dr, etiket: 'Örtü');
    } else {
      _kutu(-e / 2 - 12, ust, z0, e / 2 + 12, ust + kal, b / 2 + 10, r, desen: d, desenRenk: dr, etiket: 'Örtü');
    }
    final yan = _koy(r, 0.06);
    final sark = tur == 'pike' ? 22.0 : 18.0;
    _kutu(-e / 2 - 12, ust - sark, z0, -e / 2 - 10, ust, b / 2 + 10, yan);
    _kutu(e / 2 + 10, ust - sark, z0, e / 2 + 12, ust, b / 2 + 10, yan);
    _kutu(-e / 2 - 12, ust - sark, b / 2 + 10, e / 2 + 12, ust, b / 2 + 12, yan);
    if (tur == 'nevresim') _kutu(-e / 2 - 12, ust + kal, z0, e / 2 + 12, ust + kal + 1, z0 + 14, _ac(r, 0.5));
  }

  double _alez(Map<String, dynamic> o, double ust) {
    var ks = (o['katmanlar'] as List<dynamic>?)?.whereType<Map>().map((e) => e.cast<String, dynamic>()).toList() ?? [];
    if (ks.isEmpty) ks = [{'cm': o['yukseklik'] ?? 1.5, 'renk': o['renk'] ?? '#FFFFFF'}];
    var y = ust;
    for (var i = ks.length - 1; i >= 0; i--) {
      final kat = ks[i];
      final h = math.max(0.6, _sayi(kat['cm'], 1));
      _kutu(-en / 2 - 0.5, y, -boy / 2 - 0.5, en / 2 + 0.5, y + h, boy / 2 + 0.5, _renk(kat['renk'], Colors.white),
          desen: i == 0 && _sayi(kat['cm'], 1) >= 1 ? 'kapitone' : null);
      y += h;
    }
    final r = _renk(ks.first['renk'], Colors.white);
    if (o['etek'] == 'tam') {
      _kutu(-en / 2 - 1.1, ust - 14, -boy / 2, -en / 2 - 0.5, ust, boy / 2, r);
      _kutu(en / 2 + 0.5, ust - 14, -boy / 2, en / 2 + 1.1, ust, boy / 2, r);
      _kutu(-en / 2, ust - 14, boy / 2 + 0.5, en / 2, ust, boy / 2 + 1.1, r);
    } else if (o['etek'] == 'kose') {
      for (final sx in [-1, 1]) {
        for (final sz in [-1, 1]) {
          final x = sx * (en / 2 + 0.4), z = sz * (boy / 2 - 12);
          _kutu(x - 0.5, ust - 12, z - 2, x + 0.5, ust, z + 2, const Color(0xFF374151));
        }
      }
    }
    return y;
  }

  double _carsaf(Map<String, dynamic> o, double ust) {
    final r = _renk(o['renk'], Colors.white);
    _kutu(-en / 2 - 0.6, ust, -boy / 2 - 0.6, en / 2 + 0.6, ust + 0.8, boy / 2 + 0.6, r);
    _kutu(-en / 2 - 1.2, ust - 15, -boy / 2, -en / 2 - 0.6, ust, boy / 2, r);
    _kutu(en / 2 + 0.6, ust - 15, -boy / 2, en / 2 + 1.2, ust, boy / 2, r);
    _kutu(-en / 2, ust - 15, boy / 2 + 0.6, en / 2, ust, boy / 2 + 1.2, r);
    return ust + 0.8;
  }

  void _yastik(Map<String, dynamic> o, double x, double y, double z, {double genis = 70, double derin = 50}) {
    final tur = o['tur'];
    var st = (o['stil'] as String?) ?? 'standart';
    var h = _sayi(o['yukseklik'], 14);
    var r = _renk(o['renk'], Colors.white);
    var (d, dr) = _desen(o);
    var kilif = o['kilif'] is Map ? _harita(o['kilif']) : null;
    if (tur == 'kilif') {
      kilif = o;
      st = 'standart';
      h = 13;
    }
    if (tur == 'yastik_alez') {
      final ks = (o['katmanlar'] as List<dynamic>?) ?? [];
      r = ks.isNotEmpty ? _renk((ks.first as Map)['renk'], Colors.white) : Colors.white;
      d = 'kapitone';
      st = 'standart';
      h = 13;
    }
    if (kilif != null) {
      r = _renk(kilif['renk'], Colors.white);
      (d, dr) = _desen(kilif);
    }
    if (st == 'kontur') {
      _kutu(x, y, z, x + genis, y + h * 0.55, z + derin, r);
      _kutu(x + 2, y + h * 0.55, z + 2, x + genis - 2, y + h * 0.85, z + derin * 0.38, r);
      _kutu(x + 2, y + h * 0.55, z + derin * 0.55, x + genis - 2, y + h, z + derin - 2, r);
      final ustK = o['ust_katman'];
      if (ustK is Map) {
        _kutu(x + 2, y + h, z + derin * 0.55, x + genis - 2, y + h + 1.2, z + derin - 2, _renk(ustK['renk']));
      }
    } else if (st == 'kabarik') {
      _kutu(x, y, z, x + genis, y + h * 0.45, z + derin, r);
      _kutu(x + 3, y + h * 0.45, z + 3, x + genis - 3, y + h * 0.8, z + derin - 3, _ac(r, 0.05));
      _kutu(x + 9, y + h * 0.8, z + 8, x + genis - 9, y + h, z + derin - 8, _ac(r, 0.1), desen: d, desenRenk: dr);
    } else {
      _kutu(x, y, z, x + genis, y + h * 0.65, z + derin, r);
      _kutu(x + 5, y + h * 0.65, z + 5, x + genis - 5, y + h, z + derin - 5, _ac(r, 0.08),
          desen: st == 'delikli' ? 'daire' : d, desenRenk: st == 'delikli' ? const Color(0xFF94A3B8) : dr);
    }
    if (kilif != null && kilif['stil'] == 'oxford') {
      _kutu(x - 6, y + h * 0.3, z - 6, x + genis + 6, y + h * 0.3 + 1.2, z + derin + 6, r);
    }
    if (kilif != null && kilif['stil'] == 'bagcikli') {
      for (final dz in [0.3, 0.7]) {
        _kutu(x + genis, y + h * 0.4, z + derin * dz - 1, x + genis + 9, y + h * 0.4 + 0.8, z + derin * dz + 1, _koy(r, 0.15));
      }
    }
  }

  void _yastiklar(Map<String, dynamic> o, int adet, double ust) {
    final z = -boy / 2 + 8;
    if (adet >= 2) {
      final w = math.min(70.0, en / 2 - 9);
      _yastik(o, -en / 2 + 6, ust, z, genis: w);
      _yastik(o, 3, ust, z, genis: w);
    } else {
      _yastik(o, -35, ust, z);
    }
  }

  void _sahne(Map<String, dynamic> p) {
    var ust = p['baza'] is Map ? _baza(_harita(p['baza'])) : 0.0;
    if (p['yatak'] is Map) {
      ust = _yatak(_harita(p['yatak']), ust);
    } else {
      _hayalet(ust, 22);
      ust += 22;
    }
    if (p['ped'] is Map) {
      final h = _sayi(p['ped']['yukseklik'], 5);
      _kutu(-en / 2, ust, -boy / 2, en / 2, ust + h, boy / 2, _renk(p['ped']['renk']), desen: 'kapitone');
      ust += h;
    }
    if (p['alez'] is Map) ust = _alez(_harita(p['alez']), ust);
    if (p['carsaf'] is Map) ust = _carsaf(_harita(p['carsaf']), ust);
    if (p['baslik'] is Map) _baslik(_harita(p['baslik']));
    if (katmanlar) return; // iç yapı görünümünde örtü ve yastıklar gizlenir
    if (p['ortu'] is Map) _ortu(_harita(p['ortu']), ust);
    if (p['yastik'] is Map) {
      final y = _harita(p['yastik']);
      _yastiklar(y, (y['adet'] as num?)?.toInt() ?? (en >= 140 ? 2 : 1), ust);
    }
  }
}

// ============================================================================ çizim
class _Yuz {
  _Yuz(this.noktalar, this.derinlik, this.renk, this.kutu, this.ust);
  final List<Offset> noktalar;
  final double derinlik;
  final Color renk;
  final _Kutu kutu;
  final bool ust;
}

class _SahneBoyaci extends CustomPainter {
  _SahneBoyaci({required this.kutular, required this.aci, required this.egim, required this.olcu});
  final List<_Kutu> kutular;
  final double aci;
  final double egim;
  final String olcu;

  @override
  void paint(Canvas canvas, Size size) {
    if (kutular.isEmpty) return;
    var xmin = double.infinity, xmax = -double.infinity, ymax = 0.0, zmin = double.infinity, zmax = -double.infinity;
    for (final b in kutular) {
      xmin = math.min(xmin, b.x0);
      xmax = math.max(xmax, b.x1);
      ymax = math.max(ymax, b.y1);
      zmin = math.min(zmin, b.z0);
      zmax = math.max(zmax, b.z1);
    }
    final cx0 = (xmin + xmax) / 2, cz0 = (zmin + zmax) / 2, cy0 = ymax / 2;
    final r = math.sqrt(math.pow(xmax - xmin, 2) + math.pow(zmax - zmin, 2) + math.pow(ymax, 2)) / 2;
    final d = r * 3.4;
    final f = 0.52 * math.min(size.width, size.height * 1.25) * d / r;
    final ca = math.cos(aci), sa = math.sin(aci), ce = math.cos(egim), se = math.sin(egim);
    final merkez = Offset(size.width / 2, size.height / 2 + 10);

    List<double> kamera(double x, double y, double z) {
      final px = x - cx0, py = y - cy0, pz = z - cz0;
      final x1 = px * ca - pz * sa;
      final z1 = px * sa + pz * ca;
      return [x1, py * ce - z1 * se, py * se + z1 * ce];
    }

    Offset izdus(List<double> p) {
      final s = f / (d - p[2]);
      return merkez + Offset(p[0] * s, -p[1] * s);
    }

    final golge = [
      kamera(xmin - 12, 0, zmin - 12),
      kamera(xmax + 12, 0, zmin - 12),
      kamera(xmax + 12, 0, zmax + 12),
      kamera(xmin - 12, 0, zmax + 12),
    ].map(izdus).toList();
    canvas.drawPath(Path()..addPolygon(golge, true),
        Paint()..color = Colors.black.withValues(alpha: 0.28)..maskFilter = const MaskFilter.blur(BlurStyle.normal, 8));

    const isik = [-0.35, 0.80, 0.48];
    const yuzTanim = [
      ([0, 1, 3, 2], [-1.0, 0.0, 0.0]),
      ([4, 6, 7, 5], [1.0, 0.0, 0.0]),
      ([0, 4, 5, 1], [0.0, -1.0, 0.0]),
      ([2, 3, 7, 6], [0.0, 1.0, 0.0]),
      ([0, 2, 6, 4], [0.0, 0.0, -1.0]),
      ([1, 5, 7, 3], [0.0, 0.0, 1.0]),
    ];
    final yuzler = <_Yuz>[];
    for (final b in kutular) {
      final v = [
        for (final x in [b.x0, b.x1])
          for (final y in [b.y0, b.y1])
            for (final z in [b.z0, b.z1]) kamera(x, y, z)
      ];
      for (final (idx, n) in yuzTanim) {
        final nx = n[0] * ca - n[2] * sa;
        final nz1 = n[0] * sa + n[2] * ca;
        final ny = n[1] * ce - nz1 * se;
        final nz = n[1] * se + nz1 * ce;
        final m = idx.map((i) => v[i]).toList();
        final mx = m.fold(0.0, (a, p) => a + p[0]) / 4;
        final my = m.fold(0.0, (a, p) => a + p[1]) / 4;
        final mz = m.fold(0.0, (a, p) => a + p[2]) / 4;
        if (nx * (0 - mx) + ny * (0 - my) + nz * (d - mz) <= 0) continue;
        final parlak = 0.58 + 0.42 * math.max(0.0, nx * isik[0] + ny * isik[1] + nz * isik[2]);
        yuzler.add(_Yuz(m.map(izdus).toList(), mz + b.one, _golgele(b.renk, parlak), b, n[1] > 0));
      }
    }
    yuzler.sort((a, b) => a.derinlik.compareTo(b.derinlik));

    for (final y in yuzler) {
      final yol = Path()..addPolygon(y.noktalar, true);
      final alfa = y.kutu.saydam ? 0.30 : 1.0;
      canvas.drawPath(yol, Paint()..color = y.renk.withValues(alpha: alfa));
      _desenCiz(canvas, y, alfa);
      canvas.drawPath(
          yol,
          Paint()
            ..style = PaintingStyle.stroke
            ..strokeWidth = 0.7
            ..color = Colors.black.withValues(alpha: y.kutu.saydam ? 0.10 : 0.22));
    }

    for (final b in kutular.where((b) => b.etiket != null && b.etiket!.contains('cm'))) {
      final p = izdus(kamera(b.x1, (b.y0 + b.y1) / 2, b.z1));
      _yazi(canvas, b.etiket!, p + const Offset(8, -7), 10.5, Colors.white, arka: true);
    }
    if (olcu.isNotEmpty) {
      _yazi(canvas, olcu, Offset(size.width - 12, size.height - 22), 11.5, Colors.white.withValues(alpha: 0.85),
          sagaYasli: true);
    }
  }

  Color _golgele(Color c, double k) {
    int kanal(double v) => (v * 255).round().clamp(0, 255);
    return Color.fromARGB(255, kanal(c.r * k), kanal(c.g * k), kanal(c.b * k));
  }

  void _desenCiz(Canvas canvas, _Yuz y, double alfa) {
    final ds = y.kutu.desen;
    if (ds == null) return;
    final p = y.noktalar;
    // yüzey koordinatı: u → p0..p3 (genişlik), v → p0..p1 (boy)
    Offset bl(double u, double v) => p[0] + (p[3] - p[0]) * u + (p[1] - p[0]) * v;
    final renk = y.kutu.desenRenk;
    final kalem = Paint()
      ..strokeWidth = 0.7
      ..color = renk != null ? renk.withValues(alpha: 0.75 * alfa) : Colors.black.withValues(alpha: 0.16 * alfa);
    if (ds == 'yay') {
      if (y.ust) return;
      kalem
        ..color = Colors.white.withValues(alpha: 0.35 * alfa)
        ..strokeWidth = 0.9;
      for (var i = 1; i < 14; i++) {
        final t = i / 14;
        canvas.drawLine(Offset.lerp(p[0], p[3], t)!, Offset.lerp(p[1], p[2], t)!, kalem);
      }
      return;
    }
    if (!y.ust) return;
    switch (ds) {
      case 'kapitone' || 'waffle':
        {
          final n = ds == 'kapitone' ? 6 : 16;
          for (var i = 1; i < n; i++) {
            final t = i / n;
            canvas.drawLine(bl(t, 0), bl(t, 1), kalem);
            canvas.drawLine(bl(0, t), bl(1, t), kalem);
          }
        }
      case 'cizgili':
        for (var i = 1; i < 24; i++) {
          canvas.drawLine(bl(0, i / 24), bl(1, i / 24), kalem);
        }
      case 'serit':
        {
          final dolgu = Paint()..color = kalem.color;
          for (var i = 0; i < 8; i += 2) {
            final a = i / 8, b = (i + 1) / 8;
            canvas.drawPath(Path()..addPolygon([bl(0, a), bl(1, a), bl(1, b), bl(0, b)], true), dolgu);
          }
        }
      case 'daire':
        {
          final dolgu = Paint()..color = kalem.color;
          for (var i = 1; i < 10; i++) {
            for (var j = 1; j < 10; j++) {
              canvas.drawOval(Rect.fromCenter(center: bl(i / 10, j / 10), width: 3.2, height: 2.4), dolgu);
            }
          }
        }
      case 'karo':
        {
          const n = 8;
          for (var k = -n; k <= n; k++) {
            final u0 = k / n;
            for (final sgn in [1.0, -1.0]) {
              // u = u0 + sgn*v doğrusunu [0,1]×[0,1] karesine kırp
              final ts = <double>[0, 1];
              final aday = <double>[];
              for (final t in ts) {
                final u = u0 + sgn * t;
                if (u >= 0 && u <= 1) aday.add(t);
              }
              for (final c in [0.0, 1.0]) {
                final t = (c - u0) / sgn;
                if (t >= 0 && t <= 1) aday.add(t);
              }
              if (aday.length < 2) continue;
              final t0 = aday.reduce(math.min), t1 = aday.reduce(math.max);
              if (t1 - t0 < 1e-6) continue;
              canvas.drawLine(bl(u0 + sgn * t0, t0), bl(u0 + sgn * t1, t1), kalem);
            }
          }
        }
      case 'kapak':
        canvas.drawLine(
            bl(0.5, 0),
            bl(0.5, 1),
            Paint()
              ..color = Colors.black.withValues(alpha: 0.35)
              ..strokeWidth = 1.3);
    }
  }

  void _yazi(Canvas canvas, String metin, Offset konum, double boyut, Color renk,
      {bool arka = false, bool sagaYasli = false}) {
    final tp = TextPainter(
      text: TextSpan(text: metin, style: TextStyle(color: renk, fontSize: boyut, fontWeight: FontWeight.w600)),
      textDirection: TextDirection.ltr,
    )..layout();
    final k = sagaYasli ? konum - Offset(tp.width, 0) : konum;
    if (arka) {
      canvas.drawRRect(
          RRect.fromRectAndRadius(Rect.fromLTWH(k.dx - 4, k.dy - 2, tp.width + 8, tp.height + 4), const Radius.circular(4)),
          Paint()..color = const Color(0xCC0A1222));
    }
    tp.paint(canvas, k);
  }

  @override
  bool shouldRepaint(covariant _SahneBoyaci eski) => true;
}
