import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'api.dart';
import 'ortak.dart';
import 'sepet.dart';
import 'tema.dart';

/// Yapay zekâ destekli fiyat tahmini ekranları (backend: yz_fiyat/).
///  - YzAnalizPaneli: formül vs yapay zekâ fiyatı, maliyet kırılımı, güven, SHAP açıklaması, benzer işler, senaryolar
///  - YzFiyatSayfasi: ürün tanımı formu + analiz paneli (müşteri ve yönetici)
///  - ModelKartiSayfasi: veri seti, model karşılaştırması (MAE / MAPE / RMSE), güven kalibrasyonu, SHAP önemleri

num _n(dynamic v) => (v as num?) ?? 0;
String _yuzde(num v, [int b = 1]) => '%${ondalik(v, b)}';

Color _guvenRengi(String seviye) => switch (seviye) {
      'yuksek' => yesil,
      'orta' => sari,
      _ => kirmizi,
    };

String _guvenAdi(String seviye) => switch (seviye) {
      'yuksek' => 'yüksek',
      'orta' => 'orta',
      _ => 'düşük',
    };

// =========================================================================== analiz paneli
class YzAnalizPaneli extends StatelessWidget {
  const YzAnalizPaneli({super.key, required this.veri, this.kompakt = false, this.senaryoSec, this.senaryoEtiketi = 'Seç'});

  /// /yz-fiyat/analiz cevabı (ya da asistanın 'yz_analiz' kartı)
  final Map<String, dynamic> veri;
  final bool kompakt;

  /// Senaryo düğmesi; null ise düğme gösterilmez.
  final void Function(Map<String, dynamic> senaryo)? senaryoSec;
  final String senaryoEtiketi;

  @override
  Widget build(BuildContext context) {
    final ai = (veri['ai'] as Map?)?.cast<String, dynamic>() ?? {};
    final formul = (veri['formul'] as Map?)?.cast<String, dynamic>() ?? {};
    final guven = (veri['guven'] as Map?)?.cast<String, dynamic>() ?? {};
    final model = (veri['model_ozet'] as Map?)?.cast<String, dynamic>() ?? {};
    final aciklama = (veri['aciklama'] as Map?)?.cast<String, dynamic>();
    final benzer = (veri['benzer_isler'] as List<dynamic>? ?? []).cast<Map<String, dynamic>>();
    final senaryolar = (veri['senaryolar'] as List<dynamic>? ?? []).cast<Map<String, dynamic>>();
    final adet = _n(veri['adet']).toInt();
    final aralik = (ai['aralik'] as Map?)?.cast<String, dynamic>() ?? {};
    final fark = (veri['fark'] as Map?)?.cast<String, dynamic>() ?? {};

    final bolumler = <Widget>[
      // başlık
      Row(children: [
        Container(
          padding: const EdgeInsets.all(6),
          decoration: BoxDecoration(color: vurgu.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(8)),
          child: const Icon(Icons.auto_awesome, color: vurgu, size: 18),
        ),
        const SizedBox(width: 8),
        const Expanded(
          child: Text('Yapay zekâ fiyat analizi', style: TextStyle(fontWeight: FontWeight.w800, color: lacivert, fontSize: 15)),
        ),
      ]),
      if (model['model'] != null)
        Padding(
          padding: const EdgeInsets.only(top: 6),
          child: Tooltip(
            message: 'Ayrılmış test verisinde ortalama yüzde hata (MAPE)',
            child: Rozet('${model['model']} · test hatası ${_yuzde(_n(model['ai_MAPE']))} (formül ${_yuzde(_n(model['formul_MAPE']))})',
                renk: lacivertAcik),
          ),
        ),
      const SizedBox(height: 6),
      Text('${veri['ozet'] ?? ''}${adet > 1 ? ' · $adet adet' : ''}', style: const TextStyle(color: gri, fontSize: 12.5)),
      const SizedBox(height: 12),

      // fiyat karşılaştırması
      Wrap(spacing: 10, runSpacing: 10, children: [
        _FiyatKutusu(
          baslik: 'Formül (mevcut sistem)',
          fiyat: _n(formul['satis_fiyati']),
          alt: 'Malzeme listesi + standart işçilik, katalog düzeyinde',
          renk: gri,
        ),
        _FiyatKutusu(
          baslik: 'Yapay zekâ tahmini',
          fiyat: _n(ai['satis_fiyati']),
          alt: aralik.isEmpty ? '' : '%80 aralık: ${tl(_n(aralik['alt']))} – ${tl(_n(aralik['ust']))}',
          renk: vurgu,
          ek: fark.isEmpty ? null : '${_n(fark['yuzde']) >= 0 ? '+' : ''}${_yuzde(_n(fark['yuzde']))} formüle göre',
        ),
      ]),
      const Padding(
        padding: EdgeInsets.only(top: 6),
        child: Text('Fiyatlar adet başı teklif fiyatıdır (%15 operasyon + %20 kâr dahil); katalog ürünleriyle aynı fiyat düzeyindedir.',
            style: TextStyle(fontSize: 11.5, color: gri)),
      ),
      if (adet > 1)
        Padding(
          padding: const EdgeInsets.only(top: 6),
          child: Text(
              'Toplam ($adet adet): formül ${tl(_n((veri['toplam'] as Map?)?['formul']))} · yapay zekâ ${tl(_n((veri['toplam'] as Map?)?['ai']))}',
              style: const TextStyle(fontSize: 12, color: gri)),
        ),
      const SizedBox(height: 12),

      // güven
      if (guven.isNotEmpty) _GuvenGostergesi(guven: guven),
      const SizedBox(height: 14),

      // maliyet kırılımı
      _Baslik('Tahmini maliyet kırılımı (adet başı)'),
      _MaliyetKirilimi(ai: ai, formul: formul),
      const SizedBox(height: 14),

      // SHAP
      if (aciklama != null && (aciklama['etkiler'] as List?)?.isNotEmpty == true) ...[
        _Baslik('Fiyatı etkileyen faktörler (SHAP)',
            alt: '${aciklama['referans']} (${tl(_n(aciklama['referans_fiyat']))}) referans alınarak'),
        _ShapGrafigi(etkiler: (aciklama['etkiler'] as List).cast<Map<String, dynamic>>()),
        if ((aciklama['cumle'] as String? ?? '').isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text(aciklama['cumle'] as String, style: const TextStyle(fontSize: 12.5, color: lacivert)),
          ),
        const SizedBox(height: 14),
      ],

      // benzer işler
      if (benzer.isNotEmpty) ...[
        _Baslik('Bu fiyata en çok benzeyen geçmiş işler', alt: 'En yakın komşu (kNN) araması'),
        for (final b in benzer.take(kompakt ? 3 : 5)) _BenzerIs(b),
        const SizedBox(height: 14),
      ],

      // senaryolar
      if (senaryolar.isNotEmpty) ...[
        _Baslik('Fiyat senaryoları', alt: 'Her senaryo yapay zekâ modeliyle yeniden tahmin edilir'),
        for (final s in senaryolar) _SenaryoSatiri(s: s, sec: senaryoSec, etiket: senaryoEtiketi),
      ],
    ];

    return Container(
      constraints: BoxConstraints(maxWidth: kompakt ? 640 : 900),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: vurgu.withValues(alpha: 0.35)),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: bolumler),
    );
  }
}

class _Baslik extends StatelessWidget {
  const _Baslik(this.metin, {this.alt});
  final String metin;
  final String? alt;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 6),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(metin, style: const TextStyle(fontWeight: FontWeight.w700, color: lacivert, fontSize: 13.5)),
          if (alt != null) Text(alt!, style: const TextStyle(color: gri, fontSize: 11)),
        ]),
      );
}

class _FiyatKutusu extends StatelessWidget {
  const _FiyatKutusu({required this.baslik, required this.fiyat, required this.alt, required this.renk, this.ek});
  final String baslik;
  final num fiyat;
  final String alt;
  final Color renk;
  final String? ek;

  @override
  Widget build(BuildContext context) => Container(
        width: 260,
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: renk.withValues(alpha: 0.06),
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: renk.withValues(alpha: 0.3)),
        ),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(baslik, style: TextStyle(color: renk, fontWeight: FontWeight.w700, fontSize: 12)),
          const SizedBox(height: 2),
          Text('${tl(fiyat)} / adet', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: lacivert)),
          if (ek != null) Text(ek!, style: TextStyle(fontSize: 12, color: renk, fontWeight: FontWeight.w600)),
          if (alt.isNotEmpty) Text(alt, style: const TextStyle(fontSize: 11, color: gri)),
        ]),
      );
}

class _GuvenGostergesi extends StatelessWidget {
  const _GuvenGostergesi({required this.guven});
  final Map<String, dynamic> guven;

  @override
  Widget build(BuildContext context) {
    final puan = _n(guven['puan']).toInt();
    final seviye = guven['seviye'] as String? ?? 'orta';
    final renk = _guvenRengi(seviye);
    final uyarilar = (guven['uyarilar'] as List<dynamic>? ?? []).cast<String>();
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Row(children: [
        Icon(seviye == 'dusuk' ? Icons.warning_amber_rounded : Icons.verified_outlined, color: renk, size: 18),
        const SizedBox(width: 6),
        Text('Tahmin güveni: ${_guvenAdi(seviye)} (%$puan)', style: TextStyle(color: renk, fontWeight: FontWeight.w700)),
      ]),
      const SizedBox(height: 4),
      ClipRRect(
        borderRadius: BorderRadius.circular(4),
        child: LinearProgressIndicator(value: puan / 100, minHeight: 7, color: renk, backgroundColor: cizgi),
      ),
      for (final u in uyarilar)
        Container(
          margin: const EdgeInsets.only(top: 6),
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
          decoration: BoxDecoration(color: kirmizi.withValues(alpha: 0.08), borderRadius: BorderRadius.circular(8)),
          child: Row(children: [
            const Icon(Icons.info_outline, size: 16, color: kirmizi),
            const SizedBox(width: 6),
            Expanded(child: Text(u, style: const TextStyle(fontSize: 12, color: kirmizi))),
          ]),
        ),
    ]);
  }
}

class _MaliyetKirilimi extends StatelessWidget {
  const _MaliyetKirilimi({required this.ai, required this.formul});
  final Map<String, dynamic> ai;
  final Map<String, dynamic> formul;

  static const _adlar = {'malzeme': 'Malzeme', 'iscilik': 'İşçilik', 'aksesuar': 'Aksesuar', 'genel_gider': 'Genel gider'};
  static const _renkler = {
    'malzeme': Color(0xFF2563EB),
    'iscilik': Color(0xFF7C3AED),
    'aksesuar': Color(0xFF0891B2),
    'genel_gider': Color(0xFF9CA3AF),
  };

  @override
  Widget build(BuildContext context) {
    final b = (ai['bilesenler'] as Map?)?.cast<String, dynamic>() ?? {};
    final toplam = _n(ai['maliyet']);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      // yığılmış çubuk
      ClipRRect(
        borderRadius: BorderRadius.circular(5),
        child: SizedBox(
          height: 14,
          child: Row(children: [
            for (final k in _adlar.keys)
              if (_n(b[k]) > 0 && toplam > 0)
                Expanded(flex: (_n(b[k]) / toplam * 1000).round().clamp(1, 1000).toInt(), child: Container(color: _renkler[k])),
          ]),
        ),
      ),
      const SizedBox(height: 8),
      for (final k in _adlar.keys)
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 2),
          child: Row(children: [
            Container(width: 10, height: 10, decoration: BoxDecoration(color: _renkler[k], shape: BoxShape.circle)),
            const SizedBox(width: 6),
            Expanded(child: Text(_adlar[k]!, style: const TextStyle(fontSize: 12.5))),
            Text(tl(_n(b[k])), style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
            SizedBox(
              width: 120,
              child: Text('formül ${tl(_n(formul[k]))}',
                  textAlign: TextAlign.right, style: const TextStyle(fontSize: 11, color: gri)),
            ),
          ]),
        ),
      const Divider(height: 14),
      Row(children: [
        const Expanded(child: Text('Tahmini üretim maliyeti', style: TextStyle(fontWeight: FontWeight.w700))),
        Text(tl(toplam), style: const TextStyle(fontWeight: FontWeight.w700)),
        SizedBox(
          width: 120,
          child: Text('formül ${tl(_n(formul['maliyet']))}',
              textAlign: TextAlign.right, style: const TextStyle(fontSize: 11, color: gri)),
        ),
      ]),
      const SizedBox(height: 4),
      Wrap(spacing: 8, runSpacing: 4, children: [
        Rozet('Üretim süresi ~${_n(ai['uretim_suresi_gun']).round()} gün (formül ${_n(formul['uretim_suresi_gun']).round()})',
            renk: lacivertAcik, ikon: Icons.schedule),
        if (ai['tahmini_marj_yuzde'] != null)
          Rozet('Tahmini marj ${_yuzde(_n(ai['tahmini_marj_yuzde']))}', renk: yesil, ikon: Icons.trending_up),
      ]),
    ]);
  }
}

class _ShapGrafigi extends StatelessWidget {
  const _ShapGrafigi({required this.etkiler});
  final List<Map<String, dynamic>> etkiler;

  @override
  Widget build(BuildContext context) {
    final enBuyuk = etkiler.fold<double>(1, (m, e) => _n(e['etki_tl']).abs().toDouble() > m ? _n(e['etki_tl']).abs().toDouble() : m);
    return Column(children: [
      for (final e in etkiler.take(8))
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 3),
          child: Row(children: [
            SizedBox(
              width: 190,
              child: Text('${e['deger']}', style: const TextStyle(fontSize: 12), maxLines: 2, overflow: TextOverflow.ellipsis),
            ),
            Expanded(
              child: LayoutBuilder(builder: (context, c) {
                final yari = c.maxWidth / 2;
                final deger = _n(e['etki_tl']).toDouble();
                final w = (deger.abs() / enBuyuk * yari).clamp(2.0, yari).toDouble();
                final pozitif = deger >= 0;
                return SizedBox(
                  height: 14,
                  child: Stack(children: [
                    Positioned(left: yari - 0.5, top: 0, bottom: 0, child: Container(width: 1, color: cizgi)),
                    Positioned(
                      left: pozitif ? yari : yari - w,
                      top: 2,
                      bottom: 2,
                      child: Container(
                        width: w,
                        decoration: BoxDecoration(
                            color: pozitif ? vurgu : yesil, borderRadius: BorderRadius.circular(3)),
                      ),
                    ),
                  ]),
                );
              }),
            ),
            SizedBox(
              width: 96,
              child: Text('${_n(e['etki_tl']) >= 0 ? '+' : ''}${tl(_n(e['etki_tl']))}',
                  textAlign: TextAlign.right,
                  style: TextStyle(
                      fontSize: 12, fontWeight: FontWeight.w600, color: _n(e['etki_tl']) >= 0 ? vurgu : yesil)),
            ),
          ]),
        ),
    ]);
  }
}

class _BenzerIs extends StatelessWidget {
  const _BenzerIs(this.b);
  final Map<String, dynamic> b;

  @override
  Widget build(BuildContext context) {
    final ay = _n(b['ay_once']).toInt();
    return Container(
      margin: const EdgeInsets.only(bottom: 6),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(color: zemin, borderRadius: BorderRadius.circular(8)),
      child: Row(children: [
        Column(children: [
          Text('%${b['benzerlik']}', style: const TextStyle(fontWeight: FontWeight.w800, color: lacivertAcik)),
          const Text('benzer', style: TextStyle(fontSize: 10, color: gri)),
        ]),
        const SizedBox(width: 10),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('${b['is_no']} · ${b['adet']} adet · ${b['musteri']} · ${ay == 0 ? 'bu ay' : '$ay ay önce'}'
                '${b['acil'] == true ? ' · acil' : ''}',
                style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600)),
            Text('${b['ozet']}', style: const TextStyle(fontSize: 11, color: gri), maxLines: 2, overflow: TextOverflow.ellipsis),
          ]),
        ),
        const SizedBox(width: 8),
        Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
          Text(tl(_n(b['satis_fiyati'])), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12.5)),
          Text('${_n(b['uretim_suresi_gun']).round()} gün', style: const TextStyle(fontSize: 11, color: gri)),
        ]),
      ]),
    );
  }
}

class _SenaryoSatiri extends StatelessWidget {
  const _SenaryoSatiri({required this.s, required this.sec, required this.etiket});
  final Map<String, dynamic> s;
  final void Function(Map<String, dynamic>)? sec;
  final String etiket;

  @override
  Widget build(BuildContext context) {
    final ad = s['ad'] as String;
    final standart = ad.startsWith('Standart');
    return Container(
      margin: const EdgeInsets.only(bottom: 6),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: standart ? vurgu : cizgi, width: standart ? 1.4 : 1),
      ),
      child: Row(children: [
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(ad, style: const TextStyle(fontWeight: FontWeight.w700, color: lacivert, fontSize: 13)),
            Text('${s['ozet']}', style: const TextStyle(fontSize: 11, color: gri), maxLines: 2, overflow: TextOverflow.ellipsis),
          ]),
        ),
        const SizedBox(width: 8),
        Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
          Text(tl(_n(s['satis_fiyati'])), style: const TextStyle(fontWeight: FontWeight.w800, color: vurgu)),
          Text('formül ${tl(_n(s['formul_fiyati']))} · ~${_n(s['uretim_suresi_gun']).round()} gün',
              style: const TextStyle(fontSize: 11, color: gri)),
        ]),
        if (sec != null) ...[
          const SizedBox(width: 8),
          OutlinedButton(
            style: OutlinedButton.styleFrom(minimumSize: const Size(0, 34), padding: const EdgeInsets.symmetric(horizontal: 10)),
            onPressed: () => sec!(s),
            child: Text(etiket),
          ),
        ],
      ]),
    );
  }
}

// =========================================================================== form + analiz sayfası
class YzFiyatSayfasi extends StatefulWidget {
  const YzFiyatSayfasi({super.key, this.sepeteGit});

  /// Müşteri portalında: seçilen senaryo sepete eklenir ve sepete gidilir. Yönetici ekranında null.
  final VoidCallback? sepeteGit;

  @override
  State<YzFiyatSayfasi> createState() => _YzFiyatSayfasiState();
}

class _YzFiyatSayfasiState extends State<YzFiyatSayfasi> {
  Map<String, dynamic>? _secenek;
  Object? _hata;
  Map<String, dynamic>? _sonuc;
  bool _bekliyor = false;

  String _tip = 'yatak';
  final _en = TextEditingController(text: '160');
  final _boy = TextEditingController(text: '200');
  final _h = TextEditingController(text: '26');
  final _adet = TextEditingController(text: '1');
  final _dugme = TextEditingController(text: '0');
  String? _kumas;
  String? _dolgu;
  String _yay = 'paket';
  int _katman = 2;
  int _cekmece = 0;
  bool _havuz = false;
  int _iscilik = 1;
  final Set<String> _aksesuar = {};
  bool _acil = false;
  String _musteri = 'bayi';

  @override
  void initState() {
    super.initState();
    _yukle();
  }

  @override
  void dispose() {
    for (final c in [_en, _boy, _h, _adet, _dugme]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _yukle() async {
    try {
      final s = await Api.get('/yz-fiyat/secenekler') as Map<String, dynamic>;
      setState(() {
        _secenek = s;
        _hata = null;
      });
      _tipSec('yatak');
    } catch (e) {
      setState(() => _hata = e);
    }
  }

  Map<String, dynamic> get _tipBilgi =>
      (_secenek!['tipler'] as List).cast<Map<String, dynamic>>().firstWhere((t) => t['tip'] == _tip);
  Map<String, dynamic> get _uygun => (_tipBilgi['uygun'] as Map).cast<String, dynamic>();
  List<String> _liste(String alan) => (_uygun[alan] as List).cast<String>();

  void _tipSec(String tip) {
    setState(() {
      _tip = tip;
      final v = (_tipBilgi['varsayilan'] as List).cast<num>();
      _en.text = '${v[0]}';
      _boy.text = '${v[1]}';
      _h.text = '${v[2]}';
      _kumas = _liste('kumas').first;
      _dolgu = _liste('dolgu').first;
      _yay = tip == 'yatak' ? 'paket' : 'yok';
      _katman = (tip == 'yatak' || tip == 'yatak_pedi') ? 2 : 1;
      _cekmece = 0;
      _havuz = tip == 'baza';
      _dugme.text = '0';
      _aksesuar.clear();
      _sonuc = null;
    });
  }

  Map<String, dynamic> _spec() => {
        'tip': _tip,
        'en_cm': double.tryParse(_en.text.replaceAll(',', '.')),
        'boy_cm': double.tryParse(_boy.text.replaceAll(',', '.')),
        'yukseklik_cm': double.tryParse(_h.text.replaceAll(',', '.')),
        'kumas': _kumas,
        'dolgu': _dolgu,
        'yay': _yay,
        'katman': _katman,
        'cekmece': _cekmece,
        'havuz': _havuz,
        'dugme': int.tryParse(_dugme.text) ?? 0,
        'iscilik': _iscilik,
        'aksesuar': _aksesuar.toList(),
        'adet': int.tryParse(_adet.text) ?? 1,
        'acil': _acil,
        'musteri': _musteri,
      };

  void _specUygula(Map<String, dynamic> s) {
    setState(() {
      _kumas = s['kumas'] as String?;
      _dolgu = s['dolgu'] as String?;
      _yay = s['yay'] as String? ?? 'yok';
      _iscilik = _n(s['iscilik']).toInt();
      _dugme.text = '${s['dugme'] ?? 0}';
      _acil = s['acil'] == true;
      _aksesuar
        ..clear()
        ..addAll((s['aksesuar'] as List<dynamic>? ?? []).cast<String>());
    });
  }

  Future<void> _analizEt() async {
    setState(() => _bekliyor = true);
    try {
      final r = await Api.post('/yz-fiyat/analiz', _spec()) as Map<String, dynamic>;
      setState(() => _sonuc = r);
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    } finally {
      if (mounted) setState(() => _bekliyor = false);
    }
  }

  void _senaryoSec(Map<String, dynamic> s) {
    final spec = (s['spec'] as Map).cast<String, dynamic>();
    if (widget.sepeteGit == null) {
      _specUygula(spec);
      _analizEt();
      return;
    }
    sepet.yzEkle(spec, _n(s['satis_fiyati']).toDouble(), _n(spec['adet']).toInt(), s['ad'] as String);
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('${s['ad']} seçenek sepete eklendi')));
    widget.sepeteGit!();
  }

  @override
  Widget build(BuildContext context) {
    if (_hata != null) return HataGorunumu(hata: _hata, tekrarDene: _yukle);
    if (_secenek == null) return const Yukleniyor();
    final genis = MediaQuery.sizeOf(context).width >= 1100;
    final form = _form();
    final sonuc = _sonuc == null
        ? const BosDurum(
            ikon: Icons.auto_awesome_outlined,
            baslik: 'Ürünü tanımlayın, fiyatını yapay zekâ çıkarsın',
            aciklama: 'Formül fiyatı ile geçmiş işlerden öğrenen modelin tahmini yan yana gösterilir; maliyet kırılımı, '
                'benzer işler, tahmin güveni ve fiyatı etkileyen faktörler açıklanır.')
        : (_sonuc!['hazir'] == false
            ? BosDurum(
                ikon: Icons.hourglass_top,
                baslik: 'Yapay zekâ modeli hazırlanıyor',
                aciklama: 'Formül fiyatı: ${tl(_n((_sonuc!['formul'] as Map)['satis_fiyati']))} / adet. '
                    '${((_sonuc!['durum'] as Map?)?['hata']) ?? 'Birkaç saniye sonra tekrar deneyin.'}',
                eylem: OutlinedButton(onPressed: _analizEt, child: const Text('Tekrar dene')))
            : YzAnalizPaneli(
                veri: _sonuc!,
                senaryoSec: _senaryoSec,
                senaryoEtiketi: widget.sepeteGit == null ? 'Uygula' : 'Sepete ekle',
              ));
    return SingleChildScrollView(
      padding: const EdgeInsets.all(24),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const BolumBasligi('Yapay zekâ ile özel üretim fiyatı',
            alt: 'Mevcut formül korunur; geçmiş işlerden öğrenen model tahmini, güveni ve açıklamasıyla yanında gösterilir.'),
        if (genis)
          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            SizedBox(width: 380, child: form),
            const SizedBox(width: 20),
            Expanded(child: sonuc),
          ])
        else ...[
          form,
          const SizedBox(height: 16),
          sonuc,
        ],
      ]),
    );
  }

  Widget _secim<T>(String etiket, T? deger, Map<T, String> secenekler, void Function(T?) degisti) => Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: InputDecorator(
          decoration: InputDecoration(labelText: etiket, isDense: true),
          child: DropdownButtonHideUnderline(
            child: DropdownButton<T>(
              isDense: true,
              isExpanded: true,
              value: secenekler.containsKey(deger) ? deger : null,
              items: [for (final e in secenekler.entries) DropdownMenuItem<T>(value: e.key, child: Text(e.value))],
              onChanged: degisti,
            ),
          ),
        ),
      );

  Widget _sayi(String etiket, TextEditingController c) => Expanded(
        child: TextField(
          controller: c,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]'))],
          decoration: InputDecoration(labelText: etiket, isDense: true),
        ),
      );

  Widget _form() {
    final s = _secenek!;
    final tipler = {
      for (final t in (s['tipler'] as List).cast<Map<String, dynamic>>()) t['tip'] as String: t['ad'] as String
    };
    String ad(String grup, String k) => ((s[grup] as Map)[k] ?? k) as String;
    final kumaslar = {for (final k in _liste('kumas')) k: ad('kumaslar', k)};
    final dolgular = {for (final k in _liste('dolgu')) k: ad('dolgular', k)};
    final yaylar = {for (final k in _liste('yay')) k: ad('yaylar', k)};
    final aksesuarlar = _liste('aksesuar');
    final iscilik = {for (final e in (s['iscilik'] as Map).entries) int.parse(e.key as String): e.value as String};
    final musteri = (s['musteri'] as Map).cast<String, String>();
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(14), border: Border.all(color: cizgi)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        _secim<String>('Ürün tipi', _tip, tipler, (v) => _tipSec(v!)),
        Row(children: [
          _sayi(_tip == 'baslik' ? 'Genişlik (cm)' : 'En (cm)', _en),
          const SizedBox(width: 8),
          _sayi(_tip == 'baslik' ? 'Yükseklik (cm)' : 'Boy (cm)', _boy),
          if (_tip != 'nevresim') ...[
            const SizedBox(width: 8),
            _sayi(_tip == 'baslik' ? 'Kalınlık (cm)' : 'Yükseklik (cm)', _h),
          ],
        ]),
        const SizedBox(height: 10),
        _secim<String>('Kumaş', _kumas, kumaslar, (v) => setState(() => _kumas = v)),
        if (dolgular.length > 1 || !dolgular.containsKey('yok'))
          _secim<String>('Dolgu / sünger', _dolgu, dolgular, (v) => setState(() => _dolgu = v)),
        if (_tip == 'yatak') _secim<String>('Yay sistemi', _yay, yaylar, (v) => setState(() => _yay = v ?? 'yok')),
        if (_tip == 'yatak' || _tip == 'yatak_pedi')
          _secim<int>('Konfor katmanı', _katman, {for (var i = 1; i <= 5; i++) i: '$i katman'},
              (v) => setState(() => _katman = v ?? 1)),
        if (_tip == 'baza') ...[
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            dense: true,
            title: const Text('Havuzlu (amortisörlü kapak)'),
            value: _havuz,
            onChanged: (v) => setState(() => _havuz = v),
          ),
          _secim<int>('Çekmece', _cekmece, {0: 'Yok', 1: '1 çekmece', 2: '2 çekmece', 4: '4 çekmece'},
              (v) => setState(() => _cekmece = v ?? 0)),
        ],
        if (_tip == 'baslik' || _tip == 'baza')
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: Row(children: [_sayi('Kapitone düğme sayısı', _dugme)]),
          ),
        _secim<int>('İşçilik seviyesi', _iscilik, iscilik, (v) => setState(() => _iscilik = v ?? 1)),
        if (aksesuarlar.isNotEmpty) ...[
          const Text('Aksesuarlar', style: TextStyle(fontSize: 12, color: gri)),
          const SizedBox(height: 4),
          Wrap(spacing: 6, runSpacing: 6, children: [
            for (final a in aksesuarlar)
              FilterChip(
                label: Text(ad('aksesuarlar', a)),
                selected: _aksesuar.contains(a),
                onSelected: (v) => setState(() => v ? _aksesuar.add(a) : _aksesuar.remove(a)),
              ),
          ]),
          const SizedBox(height: 10),
        ],
        Row(children: [
          _sayi('Adet', _adet),
          const SizedBox(width: 8),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.only(top: 10),
              child: _secim<String>('Müşteri tipi', _musteri, musteri, (v) => setState(() => _musteri = v ?? 'bayi')),
            ),
          ),
        ]),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          dense: true,
          title: const Text('Acil teslim'),
          value: _acil,
          onChanged: (v) => setState(() => _acil = v),
        ),
        const SizedBox(height: 6),
        SizedBox(
          width: double.infinity,
          child: FilledButton.icon(
            onPressed: _bekliyor ? null : _analizEt,
            icon: _bekliyor
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                : const Icon(Icons.auto_awesome),
            label: const Text('Fiyatı analiz et'),
          ),
        ),
      ]),
    );
  }
}

// =========================================================================== model kartı
class ModelKartiSayfasi extends StatefulWidget {
  const ModelKartiSayfasi({super.key});

  @override
  State<ModelKartiSayfasi> createState() => _ModelKartiSayfasiState();
}

class _ModelKartiSayfasiState extends State<ModelKartiSayfasi> {
  Map<String, dynamic>? _veri;
  Object? _hata;
  bool _egitiliyor = false;

  @override
  void initState() {
    super.initState();
    _yukle();
  }

  Future<void> _yukle() async {
    try {
      final v = await Api.get('/yz-fiyat/model-karti') as Map<String, dynamic>;
      setState(() {
        _veri = v;
        _hata = null;
      });
    } catch (e) {
      setState(() => _hata = e);
    }
  }

  Future<void> _yenidenEgit() async {
    setState(() => _egitiliyor = true);
    try {
      await Api.post('/yz-fiyat/yeniden-egit', {});
      await _yukle();
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    } finally {
      if (mounted) setState(() => _egitiliyor = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_hata != null) return HataGorunumu(hata: _hata, tekrarDene: _yukle);
    if (_veri == null) return const Yukleniyor();
    final kart = (_veri!['kart'] as Map?)?.cast<String, dynamic>();
    if (kart == null) {
      return BosDurum(
        ikon: Icons.hourglass_top,
        baslik: 'Model henüz hazır değil',
        aciklama: '${(_veri!['durum'] as Map?)?['hata'] ?? 'Sunucu modeli yüklüyor ya da eğitiyor.'}',
        eylem: OutlinedButton(onPressed: _yukle, child: const Text('Yenile')),
      );
    }
    final veri = (kart['veri'] as Map).cast<String, dynamic>();
    final kars = (kart['karsilastirma'] as Map).cast<String, dynamic>();
    final secilen = kart['secilen_model'] as String;
    final cv = (kart['capraz_dogrulama'] as Map).cast<String, dynamic>();
    final bil = (kart['bilesenler'] as Map).cast<String, dynamic>();
    final guven = (kart['guven'] as Map).cast<String, dynamic>();
    final tip = (kart['tip_bazinda'] as Map).cast<String, dynamic>();
    final onem = (kart['shap_genel_onem'] as List).cast<Map<String, dynamic>>();
    final formulMape = _n((kars['Formül (mevcut sistem)'] as Map)['MAPE']);
    final aiMape = _n((kars[secilen] as Map)['MAPE']);

    return SingleChildScrollView(
      padding: const EdgeInsets.all(24),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        BolumBasligi('Yapay zekâ fiyat modeli – model kartı',
            alt: 'Eğitim: ${kart['egitim_tarihi']} · ${veri['kayit']} geçmiş iş · ${veri['ozellik']} özellik',
            sag: OutlinedButton.icon(
              onPressed: _egitiliyor ? null : _yenidenEgit,
              icon: _egitiliyor
                  ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                  : const Icon(Icons.model_training),
              label: const Text('Yeniden eğit'),
            )),
        Wrap(spacing: 14, runSpacing: 14, children: [
          for (final k in [
            KpiKart(baslik: 'Seçilen model', deger: secilen, ikon: Icons.auto_awesome, renk: vurgu),
            KpiKart(baslik: 'Test hatası (MAPE)', deger: _yuzde(aiMape, 2), ikon: Icons.track_changes, renk: yesil),
            KpiKart(baslik: 'Formül hatası (MAPE)', deger: _yuzde(formulMape, 2), ikon: Icons.functions, renk: gri),
            KpiKart(
                baslik: 'Hata azalması', deger: _yuzde(_n(kart['iyilesme_yuzde'])), ikon: Icons.trending_down, renk: lacivertAcik),
          ])
            SizedBox(width: 250, child: k),
        ]),
        const SizedBox(height: 22),
        _Kart(
          baslik: 'Satış fiyatı tahmini – ayrılmış test kümesi (${veri['test']} iş)',
          alt: 'MAE ve RMSE TL cinsinden ortalama hata, MAPE ortalama yüzde hatadır. Düşük olan daha iyidir.',
          child: _Tablo(
            basliklar: const ['Yöntem', 'MAE', 'RMSE', 'MAPE'],
            satirlar: [
              for (final e in kars.entries)
                [
                  e.key + (e.key == secilen ? '  ✓' : ''),
                  tl(_n((e.value as Map)['MAE'])),
                  tl(_n((e.value as Map)['RMSE'])),
                  _yuzde(_n((e.value as Map)['MAPE']), 2),
                ],
            ],
            vurgulu: kars.keys.toList().indexOf(secilen),
          ),
        ),
        _Kart(
          baslik: '5 katlı çapraz doğrulama ($secilen)',
          child: Text(
              'MAPE ortalama ${_yuzde(_n(cv['MAPE_ort']), 2)} ± ${ondalik(_n(cv['MAPE_std']), 2)} · katlar: '
              '${(cv['katlar'] as List).map((k) => _yuzde(_n(k), 2)).join(', ')}',
              style: const TextStyle(color: lacivert)),
        ),
        _Kart(
          baslik: 'Maliyet bileşenleri ve üretim süresi',
          alt: 'Her bileşen ayrı bir LightGBM modeliyle tahmin edilir (MAPE).',
          child: _Tablo(
            basliklar: const ['Bileşen', 'Yapay zekâ', 'Formül'],
            satirlar: [
              for (final e in bil.entries)
                [
                  {
                        'malzeme': 'Malzeme',
                        'iscilik': 'İşçilik',
                        'aksesuar': 'Aksesuar',
                        'genel_gider': 'Genel gider',
                        'uretim_suresi_gun': 'Üretim süresi',
                        'maliyet': 'Toplam maliyet',
                      }[e.key] ??
                      e.key,
                  _yuzde(_n(((e.value as Map)['AI'] as Map)['MAPE']), 2),
                  _yuzde(_n(((e.value as Map)['Formül'] as Map)['MAPE']), 2),
                ],
            ],
          ),
        ),
        _Kart(
          baslik: 'Ürün tipine göre hata',
          child: _Tablo(
            basliklar: const ['Ürün tipi', 'Test işi', 'Yapay zekâ MAPE', 'Formül MAPE'],
            satirlar: [
              for (final e in tip.values.cast<Map>())
                ['${e['ad']}', '${e['n']}', _yuzde(_n(e['ai_MAPE']), 2), _yuzde(_n(e['formul_MAPE']), 2)],
            ],
          ),
        ),
        _Kart(
          baslik: 'Tahmin güveni kalibrasyonu',
          alt: '${guven['aciklama']} ${guven['aralik'] ?? ''}: gerçek fiyatların '
              '${_yuzde(_n(guven['aralik_kapsama_yuzde']))}\'i aralığın içinde.',
          child: _Tablo(
            basliklar: const ['Güven seviyesi', 'Test işi', 'Gerçekleşen MAPE'],
            satirlar: [
              for (final k in (guven['kalibrasyon'] as List).cast<Map>())
                ['${k['seviye']}', '${k['n']}', k['MAPE'] == null ? '—' : _yuzde(_n(k['MAPE']), 2)],
            ],
          ),
        ),
        _Kart(
          baslik: 'Fiyatı en çok etkileyen özellikler (SHAP, ortalama mutlak etki)',
          child: Column(children: [
            for (final o in onem)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 3),
                child: Row(children: [
                  SizedBox(width: 180, child: Text('${o['ozellik']}', style: const TextStyle(fontSize: 12.5))),
                  Expanded(
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(3),
                      child: LinearProgressIndicator(
                        value: (_n(o['deger']) / _n(onem.first['deger'])).toDouble(),
                        minHeight: 10,
                        color: vurgu,
                        backgroundColor: zemin,
                      ),
                    ),
                  ),
                ]),
              ),
          ]),
        ),
        _Kart(
          baslik: 'Veri seti',
          child: Text(
            'Kaynak: ${veri['kaynak']}. Eğitim ${veri['egitim']} / test ${veri['test']} iş. Alanlar: '
            '${(veri['alanlar'] as List).join(', ')}.\n'
            'Veri sentetiktir: gerçekleşen maliyetler, formülün hesaba katmadığı etkilerle (malzeme fiyat artışı, kumaş '
            'firesi, toplu alım indirimi, öğrenme eğrisi, acil teslim mesaisi, müşteri tipine göre marj) simüle edilmiştir.',
            style: const TextStyle(color: lacivert, height: 1.4),
          ),
        ),
      ]),
    );
  }
}

class _Kart extends StatelessWidget {
  const _Kart({required this.baslik, this.alt, required this.child});
  final String baslik;
  final String? alt;
  final Widget child;

  @override
  Widget build(BuildContext context) => Container(
        width: double.infinity,
        margin: const EdgeInsets.only(bottom: 16),
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(14), border: Border.all(color: cizgi)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(baslik, style: const TextStyle(fontWeight: FontWeight.w700, color: lacivert, fontSize: 15)),
          if (alt != null) Padding(padding: const EdgeInsets.only(top: 2), child: Text(alt!, style: const TextStyle(color: gri, fontSize: 12))),
          const SizedBox(height: 10),
          child,
        ]),
      );
}

class _Tablo extends StatelessWidget {
  const _Tablo({required this.basliklar, required this.satirlar, this.vurgulu = -1});
  final List<String> basliklar;
  final List<List<String>> satirlar;
  final int vurgulu;

  @override
  Widget build(BuildContext context) => SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: DataTable(
          headingRowHeight: 38,
          dataRowMinHeight: 34,
          dataRowMaxHeight: 38,
          columns: [for (final b in basliklar) DataColumn(label: Text(b, style: const TextStyle(fontWeight: FontWeight.w700)))],
          rows: [
            for (var i = 0; i < satirlar.length; i++)
              DataRow(
                color: WidgetStatePropertyAll(i == vurgulu ? vurgu.withValues(alpha: 0.08) : null),
                cells: [for (final h in satirlar[i]) DataCell(Text(h))],
              ),
          ],
        ),
      );
}
