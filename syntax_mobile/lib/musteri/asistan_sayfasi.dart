import 'package:flutter/material.dart';

import '../api.dart';
import '../ortak.dart';
import '../ses/ses.dart' as ses;
import '../tema.dart';
import '../yz_fiyat.dart';
import 'onizleme_3b.dart';

/// Satış asistanı: müşteriyle sohbet eder, ihtiyacı anlar, malzeme bilgisiyle ürün önerir ve
/// müşterinin açık (yazılı ya da sesli) onayıyla siparişi oluşturur.
class AsistanSayfasi extends StatefulWidget {
  const AsistanSayfasi(
      {super.key, required this.siparislerimeGit, this.kompakt = false, this.kapat, this.tamEkran = false, this.tamEkranDegistir});
  final VoidCallback siparislerimeGit;

  /// true: sağ alttaki açılır sohbet penceresi (analiz paneli düğmeyle açılır).
  final bool kompakt;

  /// Pencereyi kapatma düğmesi (yalnızca kompakt modda).
  final VoidCallback? kapat;

  /// Açılır pencere tam sayfa modunda mı (düğmenin simgesi için).
  final bool tamEkran;

  /// Tam sayfa ↔ küçük pencere geçişi (null ise düğme gösterilmez).
  final VoidCallback? tamEkranDegistir;

  @override
  State<AsistanSayfasi> createState() => _AsistanSayfasiState();
}

class _Mesaj {
  _Mesaj.musteri(this.metin)
      : benim = true,
        kartlar = const [],
        sepet = null,
        siparis = null,
        sahne = null,
        onayBekliyor = false;

  _Mesaj.asistan(Map<String, dynamic> j)
      : benim = false,
        metin = j['cevap'] as String,
        kartlar = (j['kartlar'] as List<dynamic>? ?? []).cast<Map<String, dynamic>>(),
        sepet = j['onay_bekliyor'] == true ? j['sepet'] as Map<String, dynamic>? : null,
        siparis = j['siparis'] as Map<String, dynamic>?,
        sahne = j['sahne'] as Map<String, dynamic>?,
        onayBekliyor = j['onay_bekliyor'] == true;

  final bool benim;
  final String metin;
  final List<Map<String, dynamic>> kartlar;
  final Map<String, dynamic>? sepet;
  final Map<String, dynamic>? siparis;
  final Map<String, dynamic>? sahne;
  final bool onayBekliyor;
}

class _AsistanSayfasiState extends State<AsistanSayfasi> {
  final _girdi = TextEditingController();
  final _kaydirma = ScrollController();
  final _odak = FocusNode();
  final List<_Mesaj> _mesajlar = [];
  String? _sohbetId;
  List<String> _hizli = [];
  Map<String, dynamic>? _analiz;
  Map<String, dynamic>? _sepet;
  Map<String, dynamic>? _model;
  String _asama = 'kesif';
  bool _bekliyor = false;
  bool _dinliyor = false;
  bool _sesliYanit = false;

  @override
  void initState() {
    super.initState();
    _gonder('', gizli: true);
    Api.get('/asistan/model').then((m) {
      if (mounted) setState(() => _model = m as Map<String, dynamic>);
    }).catchError((_) {});
  }

  @override
  void dispose() {
    ses.dinlemeyiDurdur();
    ses.okumayiDurdur();
    _girdi.dispose();
    _kaydirma.dispose();
    _odak.dispose();
    super.dispose();
  }

  Future<void> _gonder(String metin, {bool gizli = false}) async {
    metin = metin.trim();
    if (_bekliyor || (!gizli && metin.isEmpty)) return;
    setState(() {
      if (!gizli) _mesajlar.add(_Mesaj.musteri(metin));
      _hizli = [];
      _bekliyor = true;
    });
    _girdi.clear();
    _asagiKaydir();
    try {
      final j = await Api.post('/asistan/mesaj', {'sohbet_id': _sohbetId, 'mesaj': metin}) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        _sohbetId = j['sohbet_id'] as String?;
        _mesajlar.add(_Mesaj.asistan(j));
        _hizli = (j['hizli'] as List<dynamic>? ?? []).cast<String>();
        _analiz = j['analiz'] as Map<String, dynamic>?;
        _sepet = j['sepet'] as Map<String, dynamic>?;
        _asama = (j['asama'] ?? 'kesif') as String;
      });
      if (_sesliYanit) ses.sesliOku(j['cevap'] as String);
    } on ApiHata catch (e) {
      if (mounted) bildir(context, e.mesaj, hata: true);
    } finally {
      if (mounted) setState(() => _bekliyor = false);
      _asagiKaydir();
      if (!gizli) _odak.requestFocus();
    }
  }

  Future<void> _yeniSohbet() async {
    ses.okumayiDurdur();
    if (_sohbetId != null) {
      try {
        await Api.post('/asistan/sifirla', {'sohbet_id': _sohbetId});
      } catch (_) {}
    }
    setState(() {
      _sohbetId = null;
      _mesajlar.clear();
      _analiz = null;
      _sepet = null;
      _asama = 'kesif';
    });
    await _gonder('', gizli: true);
  }

  void _mikrofon() {
    if (_dinliyor) {
      ses.dinlemeyiDurdur();
      setState(() => _dinliyor = false);
      return;
    }
    ses.okumayiDurdur();
    setState(() => _dinliyor = true);
    ses.dinlemeyeBasla(
      sonuc: (metin) {
        if (!mounted) return;
        _gonder(metin);
      },
      bitti: () {
        if (mounted) setState(() => _dinliyor = false);
      },
    );
  }

  void _asagiKaydir() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_kaydirma.hasClients) {
        _kaydirma.animateTo(_kaydirma.position.maxScrollExtent,
            duration: const Duration(milliseconds: 250), curve: Curves.easeOut);
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final genis = !widget.kompakt && MediaQuery.sizeOf(context).width >= 1100;
    final sohbet = _sohbetPaneli(genis);
    if (widget.kompakt) return sohbet;
    return Padding(
      padding: EdgeInsets.all(genis ? 24 : 8),
      child: genis
          ? Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Expanded(child: sohbet),
              const SizedBox(width: 20),
              SizedBox(width: 380, child: _AnalizPaneli(analiz: _analiz, sepet: _sepet, model: _model, asama: _asama)),
            ])
          : sohbet,
    );
  }

  void _analiziAc() {
    final panel = _AnalizPaneli(analiz: _analiz, sepet: _sepet, model: _model, asama: _asama);
    if (MediaQuery.sizeOf(context).width >= 700) {
      showDialog<void>(
        context: context,
        builder: (_) => Dialog(
          backgroundColor: Colors.transparent,
          child: SizedBox(width: 420, height: MediaQuery.sizeOf(context).height * 0.8, child: panel),
        ),
      );
    } else {
      showModalBottomSheet<void>(
        context: context,
        isScrollControlled: true,
        builder: (_) => SizedBox(height: MediaQuery.sizeOf(context).height * 0.8, child: panel),
      );
    }
  }

  Widget _sohbetPaneli(bool genis) {
    final koyu = widget.kompakt || widget.kapat != null; // açılır pencerede (küçük ya da tam sayfa) koyu başlık
    return Card(
      clipBehavior: Clip.antiAlias,
      shape: koyu && !widget.tamEkran ? RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)) : null,
      child: Column(children: [
        // ---------------------------------------------------- başlık
        Container(
          padding: EdgeInsets.fromLTRB(koyu ? 14 : 18, 12, 6, 12),
          decoration: koyu
              ? const BoxDecoration(
                  gradient: LinearGradient(colors: [lacivert, lacivertAcik], begin: Alignment.topLeft, end: Alignment.bottomRight))
              : const BoxDecoration(color: Colors.white, border: Border(bottom: BorderSide(color: cizgi))),
          child: Row(children: [
            Container(
              padding: const EdgeInsets.all(8),
              decoration: BoxDecoration(color: vurgu, borderRadius: BorderRadius.circular(10)),
              child: const Icon(Icons.support_agent, color: Colors.white, size: 20),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text('Satış Asistanı',
                    style: TextStyle(
                        fontWeight: FontWeight.w800, fontSize: 16, color: koyu ? Colors.white : lacivert)),
                koyu
                    ? const Row(children: [
                        Icon(Icons.circle, size: 8, color: Color(0xFF4ADE80)),
                        SizedBox(width: 5),
                        Flexible(
                          child: Text('Çevrimiçi · yapay zekâ destekli',
                              style: TextStyle(fontSize: 11.5, color: Color(0xFFCBD5E1)), overflow: TextOverflow.ellipsis),
                        ),
                      ])
                    : const Text('Yapay zekâ · malzeme bilgi bankası · sohbetten sipariş',
                        style: TextStyle(fontSize: 12, color: gri), overflow: TextOverflow.ellipsis),
              ]),
            ),
            if (ses.sesliOkumaDestekli)
              IconButton(
                tooltip: _sesliYanit ? 'Sesli yanıt açık' : 'Yanıtları sesli oku',
                isSelected: _sesliYanit,
                onPressed: () {
                  setState(() => _sesliYanit = !_sesliYanit);
                  if (!_sesliYanit) ses.okumayiDurdur();
                },
                icon: Icon(_sesliYanit ? Icons.volume_up : Icons.volume_off_outlined,
                    color: _sesliYanit ? vurgu : (koyu ? Colors.white70 : gri)),
              ),
            if (!genis)
              IconButton(
                tooltip: 'Yapay zekâ analizi',
                onPressed: _analiziAc,
                icon: Icon(Icons.insights_outlined, color: koyu ? Colors.white : lacivert),
              ),
            if (koyu)
              IconButton(
                tooltip: 'Yeni sohbet',
                onPressed: _bekliyor ? null : _yeniSohbet,
                icon: const Icon(Icons.refresh, color: Colors.white70),
              )
            else
              TextButton.icon(
                onPressed: _bekliyor ? null : _yeniSohbet,
                icon: const Icon(Icons.refresh, size: 18),
                label: const Text('Yeni sohbet'),
              ),
            if (widget.tamEkranDegistir != null)
              IconButton(
                tooltip: widget.tamEkran ? 'Küçük pencereye dön' : 'Tam sayfa aç',
                onPressed: widget.tamEkranDegistir,
                icon: Icon(widget.tamEkran ? Icons.close_fullscreen : Icons.open_in_full, color: Colors.white),
              ),
            if (widget.kapat != null)
              IconButton(
                tooltip: 'Küçült',
                onPressed: widget.kapat,
                icon: const Icon(Icons.keyboard_arrow_down, color: Colors.white),
              ),
          ]),
        ),
        // ---------------------------------------------------- mesajlar
        Expanded(
          child: Container(
            color: zemin,
            child: ListView.builder(
              controller: _kaydirma,
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
              itemCount: _mesajlar.length + (_bekliyor ? 1 : 0),
              itemBuilder: (context, i) {
                if (i == _mesajlar.length) return const _YaziyorBalonu();
                final m = _mesajlar[i];
                final sonMesaj = i == _mesajlar.length - 1;
                return _MesajGorunumu(
                  buyuk: !widget.kompakt,
                  mesaj: m,
                  aktif: sonMesaj && !_bekliyor,
                  gonder: _gonder,
                  pdfAc: (id) => Api.pdfAc(id),
                  siparislerimeGit: widget.siparislerimeGit,
                );
              },
            ),
          ),
        ),
        // ---------------------------------------------------- hızlı yanıtlar
        if (_hizli.isNotEmpty)
          Container(
            width: double.infinity,
            color: zemin,
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
            child: Wrap(spacing: 8, runSpacing: 8, children: [
              for (final h in _hizli)
                ActionChip(
                  label: Text(h),
                  backgroundColor: Colors.white,
                  side: BorderSide(color: h.startsWith('Evet') ? yesil : cizgi),
                  labelStyle: TextStyle(
                      color: h.startsWith('Evet') ? yesil : lacivert,
                      fontWeight: h.startsWith('Evet') ? FontWeight.w700 : FontWeight.w500),
                  onPressed: _bekliyor ? null : () => _gonder(h.replaceFirst(RegExp(r'^\d\.\s*'), '')),
                ),
            ]),
          ),
        // ---------------------------------------------------- giriş
        Container(
          padding: const EdgeInsets.fromLTRB(12, 10, 12, 12),
          decoration: const BoxDecoration(color: Colors.white, border: Border(top: BorderSide(color: cizgi))),
          child: Row(children: [
            Expanded(
              child: TextField(
                controller: _girdi,
                focusNode: _odak,
                textInputAction: TextInputAction.send,
                onSubmitted: _gonder,
                decoration: InputDecoration(
                  hintText: _dinliyor
                      ? 'Dinliyorum… konuşabilirsiniz'
                      : _asama == 'onay'
                          ? 'Onaylamak için "Evet, onaylıyorum" yazın ya da söyleyin'
                          : widget.kompakt
                              ? 'Mesajınızı yazın…'
                              : 'İhtiyacınızı yazın (ör. boyun ağrım var, serin tutan bir yastık)',
                  fillColor: zemin,
                ),
              ),
            ),
            const SizedBox(width: 8),
            if (ses.sesTanimaDestekli)
              IconButton.filledTonal(
                tooltip: _dinliyor ? 'Dinlemeyi durdur' : 'Sesle konuş',
                style: IconButton.styleFrom(
                    backgroundColor: _dinliyor ? kirmizi : zemin, foregroundColor: _dinliyor ? Colors.white : lacivert),
                onPressed: _bekliyor ? null : _mikrofon,
                icon: Icon(_dinliyor ? Icons.stop : Icons.mic_none),
              ),
            const SizedBox(width: 6),
            IconButton.filled(
              tooltip: 'Gönder',
              style: IconButton.styleFrom(backgroundColor: vurgu),
              onPressed: _bekliyor ? null : () => _gonder(_girdi.text),
              icon: const Icon(Icons.send),
            ),
          ]),
        ),
      ]),
    );
  }
}

// ============================================================================ mesaj balonları
class _YaziyorBalonu extends StatelessWidget {
  const _YaziyorBalonu();

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: Alignment.centerLeft,
      child: Container(
        margin: const EdgeInsets.only(top: 10),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(16)),
        child: const SizedBox(
          width: 44,
          child: LinearProgressIndicator(minHeight: 3, color: vurgu, backgroundColor: cizgi),
        ),
      ),
    );
  }
}

class _MesajGorunumu extends StatelessWidget {
  const _MesajGorunumu(
      {this.buyuk = false,
      required this.mesaj, required this.aktif, required this.gonder, required this.pdfAc, required this.siparislerimeGit});
  final _Mesaj mesaj;
  final bool buyuk;
  final bool aktif;
  final void Function(String) gonder;
  final void Function(int) pdfAc;
  final VoidCallback siparislerimeGit;

  @override
  Widget build(BuildContext context) {
    final benim = mesaj.benim;
    final balon = Container(
      constraints: const BoxConstraints(maxWidth: 640),
      margin: const EdgeInsets.only(top: 10),
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      decoration: BoxDecoration(
        color: benim ? vurgu : Colors.white,
        borderRadius: BorderRadius.only(
          topLeft: const Radius.circular(16),
          topRight: const Radius.circular(16),
          bottomLeft: Radius.circular(benim ? 16 : 4),
          bottomRight: Radius.circular(benim ? 4 : 16),
        ),
      ),
      child: SelectableText(mesaj.metin,
          style: TextStyle(color: benim ? Colors.white : lacivert, fontSize: 14.5, height: 1.4)),
    );
    return Column(crossAxisAlignment: benim ? CrossAxisAlignment.end : CrossAxisAlignment.start, children: [
      balon,
      // yapay zekâ fiyat analizi kartı (özel üretim)
      for (final k in mesaj.kartlar.where((k) => k['tur'] == 'yz_analiz'))
        Padding(
          padding: const EdgeInsets.only(top: 10),
          child: YzAnalizPaneli(
            veri: k,
            kompakt: !buyuk,
            senaryoEtiketi: 'Teklife ekle',
            senaryoSec: aktif ? (s) => gonder('${(s['ad'] as String).split(' (').first} ile teklife ekle') : null,
          ),
        ),
      if (mesaj.kartlar.any((k) => k['tur'] != 'yz_analiz'))
        Padding(
          padding: const EdgeInsets.only(top: 10),
          child: Wrap(spacing: 10, runSpacing: 10, children: [
            for (var i = 0; i < mesaj.kartlar.length; i++)
              if (mesaj.kartlar[i]['tur'] != 'yz_analiz')
                _UrunKarti(urun: mesaj.kartlar[i], sira: i + 1, aktif: aktif, sec: gonder),
          ]),
        ),
      if (mesaj.sahne != null) _SahneKarti(sahne: mesaj.sahne!, buyuk: buyuk),
      if (mesaj.sepet != null) _OnayKarti(sepet: mesaj.sepet!, aktif: aktif && mesaj.onayBekliyor, gonder: gonder),
      if (mesaj.siparis != null) _SiparisKarti(siparis: mesaj.siparis!, pdfAc: pdfAc, siparislerimeGit: siparislerimeGit),
    ]);
  }
}

class _UrunKarti extends StatelessWidget {
  const _UrunKarti({required this.urun, required this.sira, required this.aktif, required this.sec});
  final Map<String, dynamic> urun;
  final int sira;
  final bool aktif;
  final void Function(String) sec;

  @override
  Widget build(BuildContext context) {
    final uyum = (urun['uyum'] as num?)?.toInt() ?? 0;
    final nedenler = (urun['nedenler'] as List<dynamic>? ?? []).cast<String>();
    final etiketler = (urun['etiketler'] as List<dynamic>? ?? []).cast<String>();
    final ad = urun['ad'] as String;
    final uyumRenk = uyum >= 75 ? yesil : (uyum >= 50 ? sari : gri);
    return Container(
      constraints: const BoxConstraints(maxWidth: 300),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: sira == 1 && uyum > 0 ? vurgu : cizgi, width: sira == 1 && uyum > 0 ? 1.6 : 1),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          UrunGorseli(yol: urun['gorsel'] as String?, kategori: urun['kategori'] as String, boyut: 56, yuvarlak: 10),
          const SizedBox(width: 10),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(ad, style: const TextStyle(fontWeight: FontWeight.w700, color: lacivert), maxLines: 2),
              Text(urun['fiyat_metni'] as String,
                  style: const TextStyle(fontWeight: FontWeight.w700, color: vurgu, fontSize: 13)),
            ]),
          ),
          if (uyum > 0)
            Column(children: [
              Text('%$uyum', style: TextStyle(fontWeight: FontWeight.w800, color: uyumRenk, fontSize: 16)),
              const Text('uyum', style: TextStyle(fontSize: 10.5, color: gri)),
            ]),
        ]),
        const SizedBox(height: 10),
        _Bilgi('Kumaş', urun['kumas'] as String? ?? '—'),
        if ((urun['dolgu'] as String? ?? '—') != '—') _Bilgi('Dolgu', urun['dolgu'] as String),
        if ((urun['alt_katman'] as String? ?? '—') != '—') _Bilgi('Ek', urun['alt_katman'] as String),
        const SizedBox(height: 8),
        Wrap(spacing: 4, runSpacing: 4, children: [
          for (final n in nedenler)
            _Etiket(n, renk: n.startsWith('dikkat') || n.contains('aşıyor') ? kirmizi : yesil, ikon: true),
          for (final e in etiketler.where((e) => !nedenler.contains(e)).take(4)) _Etiket(e, renk: gri),
        ]),
        const SizedBox(height: 10),
        Row(children: [
          Expanded(
            child: OutlinedButton(
              style: OutlinedButton.styleFrom(minimumSize: const Size(0, 38), foregroundColor: lacivert),
              onPressed: aktif ? () => sec('$ad olsun') : null,
              child: const Text('Bunu seç'),
            ),
          ),
          if (urun['onizleme'] is Map) ...[
            const SizedBox(width: 6),
            OutlinedButton.icon(
              style: OutlinedButton.styleFrom(
                  minimumSize: const Size(0, 38), foregroundColor: vurgu, padding: const EdgeInsets.symmetric(horizontal: 10)),
              onPressed: () => _onizlemeAc(context, urun),
              icon: const Icon(Icons.view_in_ar, size: 18),
              label: const Text('3B'),
            ),
          ],
        ]),
      ]),
    );
  }
}

void _onizlemeAc(BuildContext context, Map<String, dynamic> urun) {
    final ad = urun['ad'] as String;
    showDialog<void>(
      context: context,
      builder: (ctx) => Dialog(
        insetPadding: const EdgeInsets.all(16),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 640),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Row(children: [
                Expanded(
                  child: Text(ad, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16, color: lacivert)),
                ),
                IconButton(onPressed: () => Navigator.of(ctx).pop(), icon: const Icon(Icons.close)),
              ]),
              const SizedBox(height: 6),
              Onizleme3B(
                veri: (urun['onizleme'] as Map).cast<String, dynamic>(),
                yukseklik: 380,
                baslik: '${urun['fiyat_metni']} · ${urun['ebat'] ?? ''}',
              ),
              const SizedBox(height: 10),
              _Bilgi('Kumaş', urun['kumas'] as String? ?? '—'),
              if ((urun['dolgu'] as String? ?? '—') != '—') _Bilgi('İç yapı', urun['dolgu'] as String),
              if ((urun['alt_katman'] as String? ?? '—') != '—') _Bilgi('Ek', urun['alt_katman'] as String),
              _Bilgi('Öne çıkan', urun['ozellikler'] as String? ?? '—'),
              if ((urun['sekil'] as String? ?? '').isNotEmpty) _Bilgi('Form', urun['sekil'] as String),
              const SizedBox(height: 4),
              const Text('Görsel temsilidir; ölçüler ürün ebadına göre ölçeklenir.', style: TextStyle(fontSize: 11, color: gri)),
            ]),
          ),
        ),
      ),
    );
}

class _SahneKarti extends StatelessWidget {
  const _SahneKarti({required this.sahne, this.buyuk = false});
  final Map<String, dynamic> sahne;
  final bool buyuk;

  @override
  Widget build(BuildContext context) {
    final parcalar = (sahne['parcalar'] as Map<String, dynamic>? ?? {}).values
        .whereType<Map>()
        .map((p) => p['ad'])
        .whereType<String>()
        .toList();
    return Container(
      constraints: BoxConstraints(maxWidth: buyuk ? 720 : 460),
      margin: const EdgeInsets.only(top: 10),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Onizleme3B(veri: sahne, yukseklik: buyuk ? 380 : 250, baslik: sahne['baslik'] as String? ?? '3B önizleme'),
        if (parcalar.isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Wrap(spacing: 4, runSpacing: 4, children: [for (final p in parcalar) _Etiket(p, renk: lacivert)]),
          ),
      ]),
    );
  }
}

class _Bilgi extends StatelessWidget {
  const _Bilgi(this.etiket, this.deger);
  final String etiket;
  final String deger;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 3),
      child: Text.rich(
        TextSpan(children: [
          TextSpan(text: '$etiket: ', style: const TextStyle(fontWeight: FontWeight.w600, color: lacivert)),
          TextSpan(text: deger),
        ]),
        style: const TextStyle(fontSize: 12, color: gri),
      ),
    );
  }
}

class _Etiket extends StatelessWidget {
  const _Etiket(this.metin, {required this.renk, this.ikon = false});
  final String metin;
  final Color renk;
  final bool ikon;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(color: renk.withValues(alpha: 0.10), borderRadius: BorderRadius.circular(20)),
      child: Text(ikon ? '✓ $metin' : metin,
          style: TextStyle(color: renk, fontSize: 11, fontWeight: ikon ? FontWeight.w600 : FontWeight.w500)),
    );
  }
}

class _OnayKarti extends StatelessWidget {
  const _OnayKarti({required this.sepet, required this.aktif, required this.gonder});
  final Map<String, dynamic> sepet;
  final bool aktif;
  final void Function(String) gonder;

  @override
  Widget build(BuildContext context) {
    final kalemler = (sepet['kalemler'] as List<dynamic>).cast<Map<String, dynamic>>();
    return Container(
      constraints: const BoxConstraints(maxWidth: 460),
      margin: const EdgeInsets.only(top: 10),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
          color: Colors.white, borderRadius: BorderRadius.circular(14), border: Border.all(color: vurgu, width: 1.4)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Row(children: [
          Icon(Icons.fact_check_outlined, color: vurgu, size: 20),
          SizedBox(width: 8),
          Text('Sipariş özeti · onayınız bekleniyor', style: TextStyle(fontWeight: FontWeight.w700, color: lacivert)),
        ]),
        const SizedBox(height: 10),
        for (final k in kalemler)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 3),
            child: Row(children: [
              Expanded(child: Text('${k['adet']} × ${k['urun_adi']}', style: const TextStyle(fontSize: 13))),
              Text(tl(k['tutar'] as num), style: const TextStyle(fontSize: 13)),
            ]),
          ),
        const Divider(height: 18),
        TutarSatiri('Ürün toplamı', sepet['malzeme_toplami'] as num),
        TutarSatiri('Operasyon gideri', sepet['operasyon_gideri'] as num),
        TutarSatiri('Kâr payı', sepet['kar_marji'] as num),
        TutarSatiri('Genel toplam', sepet['genel_toplam'] as num, vurgulu: true),
        const SizedBox(height: 6),
        const Text('Tutarlar sistemin hesap motorundan gelir; yapay zekâ fiyat üretmez.',
            style: TextStyle(fontSize: 11.5, color: gri)),
        if (aktif) ...[
          const SizedBox(height: 12),
          Row(children: [
            Expanded(
              child: FilledButton.icon(
                style: FilledButton.styleFrom(backgroundColor: yesil),
                onPressed: () => gonder('Evet, onaylıyorum'),
                icon: const Icon(Icons.check),
                label: const Text('Evet, onaylıyorum'),
              ),
            ),
            const SizedBox(width: 8),
            OutlinedButton(onPressed: () => gonder('Hayır, düzenleyelim'), child: const Text('Düzenle')),
          ]),
        ],
      ]),
    );
  }
}

class _SiparisKarti extends StatelessWidget {
  const _SiparisKarti({required this.siparis, required this.pdfAc, required this.siparislerimeGit});
  final Map<String, dynamic> siparis;
  final void Function(int) pdfAc;
  final VoidCallback siparislerimeGit;

  @override
  Widget build(BuildContext context) {
    return Container(
      constraints: const BoxConstraints(maxWidth: 460),
      margin: const EdgeInsets.only(top: 10),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: yesil.withValues(alpha: 0.06),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: yesil),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          const Icon(Icons.verified, color: yesil),
          const SizedBox(width: 8),
          Expanded(
            child: Text('Sipariş oluşturuldu · ${siparis['seri_no']}',
                style: const TextStyle(fontWeight: FontWeight.w800, color: lacivert)),
          ),
        ]),
        const SizedBox(height: 6),
        Text('${siparis['urun_adedi']} ürün · ${siparis['kalem_sayisi']} kalem · durum: ${siparis['durum']}',
            style: const TextStyle(color: gri, fontSize: 12.5)),
        TutarSatiri('Genel toplam', siparis['toplam_tutar'] as num, vurgulu: true),
        const SizedBox(height: 8),
        Wrap(spacing: 8, runSpacing: 8, children: [
          FilledButton.icon(
            onPressed: () => pdfAc(siparis['id'] as int),
            icon: const Icon(Icons.picture_as_pdf_outlined),
            label: const Text('Teklif PDF'),
          ),
          OutlinedButton.icon(
            onPressed: siparislerimeGit,
            icon: const Icon(Icons.receipt_long_outlined),
            label: const Text('Siparişlerim'),
          ),
        ]),
      ]),
    );
  }
}

// ============================================================================ yapay zekâ analiz paneli
class _AnalizPaneli extends StatelessWidget {
  const _AnalizPaneli({required this.analiz, required this.sepet, required this.model, required this.asama});
  final Map<String, dynamic>? analiz;
  final Map<String, dynamic>? sepet;
  final Map<String, dynamic>? model;
  final String asama;

  static const _niyetAdi = {
    'selam': 'Selamlaşma',
    'urun_talebi': 'Ürün talebi / ihtiyaç',
    'soru': 'Ürün sorusu',
    'secim': 'Ürün seçimi',
    'onay': 'Onay',
    'red': 'Ret',
    'sepet': 'Sepet sorgusu',
    'bitir': 'Siparişi tamamlama',
    'sifirla': 'Sıfırlama',
    'tesekkur': 'Teşekkür',
    'ucuz': 'Daha ucuz arama',
    'baska': 'Başka seçenek',
    'cikar': 'Sepetten çıkarma',
  };
  static const _asamalar = [
    ('kesif', 'İhtiyaç'),
    ('oneri', 'Öneri'),
    ('ebat', 'Ebat'),
    ('adet', 'Adet'),
    ('sepet', 'Sepet'),
    ('onay', 'Onay'),
    ('tamam', 'Sipariş'),
  ];

  @override
  Widget build(BuildContext context) {
    final slotlar = (analiz?['slotlar'] as Map<String, dynamic>?) ?? {};
    final adimlar = (analiz?['adimlar'] as List<dynamic>? ?? []).cast<String>();
    final olasiliklar = (analiz?['olasiliklar'] as List<dynamic>? ?? []);
    const baslik = TextStyle(fontSize: 11.5, letterSpacing: 1.2, fontWeight: FontWeight.w700, color: Color(0xFF8FB8FF));
    return Container(
      decoration: BoxDecoration(color: lacivert, borderRadius: BorderRadius.circular(14)),
      child: ListView(padding: const EdgeInsets.all(18), children: [
        const Row(children: [
          Icon(Icons.auto_awesome, color: vurgu, size: 18),
          SizedBox(width: 8),
          Text('YAPAY ZEKÂ ANALİZİ', style: TextStyle(color: Colors.white, fontWeight: FontWeight.w800, letterSpacing: 1)),
        ]),
        const SizedBox(height: 4),
        Text('Asistanın son mesajdan anladıkları ve attığı adımlar',
            style: TextStyle(color: Colors.white.withValues(alpha: 0.6), fontSize: 12)),
        const SizedBox(height: 16),
        // aşama çizelgesi
        Wrap(spacing: 4, runSpacing: 4, children: [
          for (final a in _asamalar)
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              decoration: BoxDecoration(
                color: a.$1 == asama ? vurgu : Colors.white.withValues(alpha: 0.07),
                borderRadius: BorderRadius.circular(20),
              ),
              child: Text(a.$2,
                  style: TextStyle(
                      color: a.$1 == asama ? Colors.white : Colors.white.withValues(alpha: 0.55),
                      fontSize: 11.5,
                      fontWeight: FontWeight.w600)),
            ),
        ]),
        const SizedBox(height: 18),
        const Text('NİYET SINIFLANDIRMA', style: baslik),
        const SizedBox(height: 8),
        if (analiz == null)
          Text('Sohbet başlayınca burada görünecek.', style: TextStyle(color: Colors.white.withValues(alpha: 0.6)))
        else
          for (final o in olasiliklar)
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Expanded(
                    child: Text(_niyetAdi[(o as List)[0]] ?? '${o[0]}',
                        style: const TextStyle(color: Colors.white, fontSize: 12.5)),
                  ),
                  Text('%${((o[1] as num) * 100).round()}', style: const TextStyle(color: Colors.white, fontSize: 12.5)),
                ]),
                const SizedBox(height: 3),
                ClipRRect(
                  borderRadius: BorderRadius.circular(4),
                  child: LinearProgressIndicator(
                    value: (o[1] as num).toDouble(),
                    minHeight: 5,
                    color: o == olasiliklar.first ? vurgu : const Color(0xFF8FB8FF),
                    backgroundColor: Colors.white.withValues(alpha: 0.08),
                  ),
                ),
              ]),
            ),
        if (analiz != null)
          Text('Dil anlama: ${analiz!['nlu']}', style: TextStyle(color: Colors.white.withValues(alpha: 0.55), fontSize: 11.5)),
        const SizedBox(height: 18),
        const Text('ÇIKARILAN BİLGİLER', style: baslik),
        const SizedBox(height: 6),
        for (final e in slotlar.entries)
          Container(
            padding: const EdgeInsets.symmetric(vertical: 7),
            decoration: BoxDecoration(border: Border(top: BorderSide(color: Colors.white.withValues(alpha: 0.08)))),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              SizedBox(
                width: 120,
                child: Text(e.key, style: TextStyle(color: Colors.white.withValues(alpha: 0.6), fontSize: 12.5)),
              ),
              Expanded(
                child: Text('${e.value}',
                    textAlign: TextAlign.right,
                    style: TextStyle(
                        color: e.value == '—' ? Colors.white.withValues(alpha: 0.35) : Colors.white,
                        fontSize: 12.5,
                        fontWeight: FontWeight.w600)),
              ),
            ]),
          ),
        const SizedBox(height: 18),
        const Text('AJAN ADIMLARI', style: baslik),
        const SizedBox(height: 8),
        Container(
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(color: Colors.black.withValues(alpha: 0.25), borderRadius: BorderRadius.circular(8)),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            if (adimlar.isEmpty) const Text('—', style: TextStyle(color: Color(0xFF8FB8FF))),
            for (final a in adimlar)
              Padding(
                padding: const EdgeInsets.only(bottom: 4),
                child: Text('› $a',
                    style: const TextStyle(color: Color(0xFF8FB8FF), fontFamily: 'monospace', fontSize: 11.5, height: 1.35)),
              ),
          ]),
        ),
        if (sepet != null) ...[
          const SizedBox(height: 18),
          const Text('SEPET (HESAP MOTORU)', style: baslik),
          const SizedBox(height: 6),
          Text(tl(sepet!['genel_toplam'] as num),
              style: const TextStyle(color: Colors.white, fontSize: 22, fontWeight: FontWeight.w800)),
          Text('${(sepet!['kalemler'] as List).length} kalem · operasyon %15 + kâr %20 dahil',
              style: TextStyle(color: Colors.white.withValues(alpha: 0.6), fontSize: 12)),
        ],
        if (model != null) ...[
          const SizedBox(height: 18),
          const Text('MODEL BİLGİSİ', style: baslik),
          const SizedBox(height: 6),
          Text(
            '${model!['niyet_modeli']}\n'
            '${model!['niyet_sayisi']} niyet · ${model!['egitim_ornegi']} eğitim cümlesi · '
            'birini-dışarıda-bırak doğruluğu %${((model!['loo_dogruluk'] as num) * 100).round()}\n'
            'Bilgi bankası: ${model!['bilgi_bankasi_urun']} ürün modeli (malzeme analizi)\n'
            'Öneri: ${model!['oneri_modeli']}\n'
            'LLM: ${model!['llm'] == true ? 'açık (${model!['llm_modeli']})' : 'kapalı, yerel modeller çalışıyor'}',
            style: TextStyle(color: Colors.white.withValues(alpha: 0.7), fontSize: 11.5, height: 1.45),
          ),
        ],
      ]),
    );
  }
}
