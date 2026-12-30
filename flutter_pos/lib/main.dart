import 'package:flutter/material.dart';

import 'store.dart';
import 'screens.dart';

const ink = Color(0xFF152D32);
const teal = Color(0xFF087F74);
const canvas = Color(0xFFF5F7F8);
const muted = Color(0xFF6C7E82);
const border = Color(0xFFE4EBEC);

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(PosApp());
}

class PosApp extends StatefulWidget {
  PosApp({super.key, PosStore? store}) : store = store ?? PosStore();
  final PosStore store;
  @override
  State<PosApp> createState() => _PosAppState();
}

class _PosAppState extends State<PosApp> {
  bool ready = false;
  @override
  void initState() {
    super.initState();
    widget.store.restore().whenComplete(() {
      if (mounted) setState(() => ready = true);
    });
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'Prescriptoo POS',
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      useMaterial3: true,
      scaffoldBackgroundColor: canvas,
      colorScheme: ColorScheme.fromSeed(
        seedColor: teal,
        primary: teal,
        surface: Colors.white,
      ),
      textTheme: ThemeData.light().textTheme.apply(
        bodyColor: ink,
        displayColor: ink,
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: canvas,
        foregroundColor: ink,
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: Colors.white,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 16,
          vertical: 17,
        ),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: border),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: border),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size(48, 52),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
          ),
          textStyle: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          minimumSize: const Size(48, 48),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
          ),
          side: const BorderSide(color: border),
        ),
      ),
      dividerTheme: const DividerThemeData(color: border, thickness: 1),
    ),
    home: AnimatedBuilder(
      animation: widget.store,
      builder: (context, _) => !ready
          ? const Scaffold(body: Center(child: CircularProgressIndicator()))
          : widget.store.session == null
          ? LoginScreen(store: widget.store)
          : PosShell(store: widget.store),
    ),
  );
}
