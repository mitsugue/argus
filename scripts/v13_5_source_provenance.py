#!/usr/bin/env python3
"""Acquire and admit the exact accepted V13 source for V13.5 release control.

The release starts from an intentionally shallow checkout.  This module always
asks the configured remote for the exact accepted commit, binds FETCH_HEAD to
that request, verifies its tree, and then performs the product semantic diff.
Pre-merge and production call this same implementation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import urllib.parse
from typing import Any, Dict, Mapping, Optional


SCHEMA = "argus-v13-5-source-provenance-v1"
PRODUCT_VERSION = "v13.9.59"
ACCEPTED_V13_SOURCE = "32adf932bbcf10ff7e90a5d3c2ea5d7700d52143"
ACCEPTED_V13_TREE = "be11f4d0b740654670b054c8cc97f44bb4d1ef61"
CANONICAL_REMOTE = "https://github.com/mitsugue/argus.git"
ROOT = pathlib.Path(__file__).resolve().parents[1]

# A renamed historical report is identified by its accepted source blob, not
# by embedding its retired path in the current product or audit output.
# This permits removal only with the named replacement present and changed.
HISTORICAL_REPLACED_BLOBS = {
    "a9ce5f34b3b377819256d274fa18c4bd0a6c5cb9":
        "artifacts/round2-jp-market-engine-registry-coverage-v1.json",
}

# Reviewed model and operational fixes, limited to these exact file contents.
# These paths are NOT added to the general allowlist; future edits fail closed.
REVIEWED_EXTENSION_BLOBS = {
    'test_argus_subject_comparison_explanation.py': '7dbd8ed0045dc178bd8325e9c3cdd16450efd0e8',
    'test_argus_owner_archive_admission_reuse.py': '2b8de35e7c80d2385df71f26d9255f9a8d313888',
    'test_argus_owner_prior_view_packing.py': 'b035d463e7402ae433fa8c21915862332beecbc9',
    'docs/operations/owner-dialogue-segmented-recovery.md': '03fbe418fc9aa76bf216bfe674def29138ce9c05',
    'test_argus_owner_dialogue_segments.py': '2068c4d18a6631df81ee84a0c7996f01caf28348',
    'argus_owner_dialogue_segments.py': '2ade95e7b41b355b503b2ba67e32de852f04829f',
    'docs/operations/owner-prior-context-packing.md': '3ce455f49fb79106558ff813f3952886ec0a1660',
    'test_argus_owner_context_storage_bytes.py': '96dc265ed2851e3042e951b8a7758419cf400514',
    'test_argus_owner_prior_context_packing.py': '7a84f179b3cdf800417cbb98b6faa377debc7008',
    'test_argus_owner_retained_completion.py': '752f87c422a2825356f60852184e9a1b7d9d9c62',
    'docs/operations/owner-overview-retained-save.md': 'd16a54029abe24649ba6fcc6010987d70c9291f1',
    'test_private_diagnostics_conflict.py': '1fcf2e634f32a4346af75b0ad7ead5d0ac0cef39',
    'docs/operations/private-diagnostics-conflicts.md': '6cf5d663d424c539690ed4d13005efff81be511f',
    'test_argus_owner_presentation_required.py': '66e4a7e1456d813da524ec9d2c6945024de499f5',
    'docs/operations/dated-sector-classification.md': '1aa25e239c968f10587fee97066db6c40d670b4c',
    'test_argus_dated_classification.py': '0f8e90de50c9f5c23b042ef1fff729555a5abccc',
    'argus_market_classification.py': '4b2e733f059841ebc2b349a1a0d5f4c1f5ed8948',
    'test_argus_comparison_preparation.py': '36d7569049e9851b4d6cc49bd140261c8440d2a4',
    'argus_comparison_preparation.py': '3b1de681f55db9acca279c44e7e4adc6d3d9b8f8',
    # 候補再作成の固定項目と数値・来歴不変の正確な検査。
    # Exact batch-local reaction close preparation and unchanged validation.
    'test_jp_market_reaction_preparation.py': '351a468f9c4751e144e728b5ff14554f0945ac29',
    # Exact historical-candidate cutoff cache and receipt boundary regressions.
    'test_jp_market_candidate_window_cache.py': '0bbf16a9e608e414bc1c475b2f0d0d93f6e06d73',
    # Exact bounded per-call comparison preparation and numerical parity.
    'test_jp_market_backtest_preparation.py': '32b5ced0657ba19d31a1a4331c51d7ce7287fc57',
    'docs/operations/comparison-preparation-reuse.md': 'fe5baf3ebb9fda9976d1e5f536d5ff61b4aa4bcb',

    # 既存の入力更新の実行側だけを記録する固定項目と境界検査。
    'argus_input_preparation_timing.py': '1c6801b04a2d6cfe28dd4589c83642b8e4ccfac2',
    'test_argus_input_preparation_timing.py': 'eb30801b17df160e849b35d510af7f11d7333109',
    'docs/operations/input-preparation-timing.md': 'cb547f4c57f1f25d39b2269ecf7ccc20b80c64b3',
    # Exact edit-distance implementation parity regression.
    'test_jp_market_order_distance.py': '3fb226c65d432bd7f2c835ab2833150aa768830d',
    'test_argus_macro_post_completion.py': 'bd7f1067e525f024c7d09321ef0feb6bb788e0fe',
    # Exact retired-residency and private-loader ownership regression.
    'test_argus_retired_asset_residency_runtime.py': 'd615682758101fd655c5d9d45fd3266ff1d70880',
    # Private parsed-copy lifetime and retired-report residency contract.
    'docs/ops/parsed-restore-and-retired-residency.md': '6005b51290269ca702f1635a289e4cfea25a08b9',
    'test_argus_parsed_restore_snapshots.py': '831657e5e1291fe3be795f53e627f36d005b3a46',
    'test_argus_verified_projection_runtime.py': '31dbae45f12b666492e8d39d0e53930ae3fb0c6e',
    'docs/ops/verified-snapshot-persistence.md': 'c77267ecdc4044163f31f73e792382fbeaf01613',
    'test_argus_verified_persistence_projection.py': '387e336e60d2300d29ca4ec2eab4475429c5b1b0',
    'test_argus_derived_cache_runtime.py': 'ba86296508e59ea6ca38adac12882f1a914ffdcf',
    'test_argus_derived_cache_verification.py': '6573189387a701167733d04c6f6413fab170878c',
    'docs/operations/saved-corporate-earnings-calendar.md': 'c7c8e5b5dc946e1ac0042e8c955a0dce10f01e95',
    'test_argus_financial_verification_timing.py': 'cdd13a83254f5fb6ce35606116367f22492ab130',
    'test_argus_corporate_earnings_calendar.py': '1523b025ec4de91d171c1527af6f9475da527d67',
    'test_argus_corporate_calendar_route.py': '5f3b6ca1f80c434da727659955701a23277cfbd1',
    'argus_corporate_earnings_calendar.py': '6a2b727c3f8939bbb839c9c0ef81fc2a8fd77add',
    'test_jp_market_feature_replay_prefix.py': '7d7ef840dab5fffaf018f9f941d1277ed808fd64',
    # 予測失敗の正規化入力を既存の非公開保存へ渡す正確な内容。
    'argus_prediction_failure_input.py': 'e7ebebf90f17a248d7c0d3fb986c000f2c039fd8',
    'test_argus_comparison_calibration_restore.py': 'edcff6b9c5e2b2678ee5e95016a18d72fb2645a8',
    'test_argus_analog_series_glue.py': '0255c2e5d6a03263a02b2b71b2e69ed9c0b2e46c',
    'test_jp_market_feature_tail_reuse.py': '54d327baedad7ca588d6c76241b0aa6f3a00e0fc',
    'test_argus_market_input_warm_coalescing.py': 'd730d15a4e1fcdbb46cf2e4c74fb892247184d4b',
    'test_argus_prediction_failure_input.py': '332caa0f400965585cf5293f6fd00e2b298ab8b2',
    # 受領記録と営業日時を明示した回収検査の正確な内容。
    'test_argus_v12_2_3.py': 'c66e88717ae7dbb360206d1179feae707432f775',
    # 日銀の公式決定文と受領・事前記録の境界を検査した正確な内容。
    'argus_boj_policy_result.py': '2b2da4cbfded245c3fd4065f974314f7a75e298b',
    'test_argus_boj_policy_result.py': 'f8efca2d1b961b6d53a7fc3ace9142f2da77d6c0',
    # 2026-10-23 オーナー承認: 答え合わせのデータの名前に指数(INDEX)を足した正確な内容(日経平均そのものへの置き換え)。
    # 承認の言葉は argus_market_replay.py の build_context のコメントに記録。次の変更はまた止まる。
    'argus_market_replay.py': '14510c24ebf337da81b778456d03830caa9d244f',
    # 2026-10-23 オーナー承認: 米国の日足(OHLCV_BAR)の優先順の先頭に moomoo の確定足を加え、
    # 日経平均そのものの値(INDEX_LEVEL)の取得元に立花・Yahoo の遅延値を置いた正確な内容。
    # 取得元の優先順位は維持し、時点検査の独立所有を保つコピー処理削減を含む正確な内容。
    # このpinを将来の編集への一般的な許可として流用しない。
    'argus_market_data_truth.py': '89ff47c5ffde96ff04e2345a30f35fc29ea130f0',
    # 時点検査の全証明一致・入れ子の独立所有・検査後の原入力変更を検証した正確な内容。
    'test_argus_market_data_truth.py': 'dd1996634d4b1e63a6f291e1a958b0698bb400eb',
    # 受領済みの公式結果を既存の見立てとニュースへ渡す正確な内容。
    'argus_macro_material.py': 'a93003313d6737e69f48c9769e45f5c5c09ee9dc',
    'test_argus_macro_material.py': 'ea6f6a0f04a2d89d14da1564c613420b6acba98f',
    'docs/operations/official-macro-material.md': 'fe1a36ec2fac6168851d76a14f5407575f371763',
    'web/scripts/official-macro-results.test.cjs': '2b17eeccf570ae468d8cf156f7f0c0a6d54a7ebf',
    # 通常復帰の本人確認と暗号化済み表示復元に限った正確な検査済み内容。
    'web/scripts/owner-cookie-resume.test.cjs': 'ba8558f6d3ea5eb7fd413767f108e4f0da873d1c',
    'web/scripts/resume-extra-readers.test.cjs': '84d9eddf04cfac8f9acb3495332d91b9382e75f1',
    'web/scripts/resume-retained-news.test.cjs': 'dd70bb028a1d41641a1211c5928e05e1c9495857',
    'web/scripts/session-view-checkpoint.test.cjs': '035790a14c252bb3d0b17fc516df796365d7f68b',
    'web/src/lib/sessionViewCheckpoint.ts': '80b37d805c58421d942def76de5d378e8449068c',
    'web/src/lib/sharedPollingStore.ts': '78133e9e7a35b1596c4de46a518f8c36782e6fec',
    # Static-only prompt cache boundary and optional write-usage compatibility.
    'test_argus_brief_prompt_cache.py': 'ba3f26e20e7bb1b03155227634d730023db5ef10',
    # 信用環境の公式入力・保存・表示を確認した正確な内容。
    'argus_credit_conditions.py': '105821dbe9aa30eef2eeca58f86d67eedebba720',
    'docs/operations/credit-conditions.md': '8b0ecf232effff256091c4f0de8f10805e942474',
    'test_argus_credit_conditions.py': '5e2b480f70ce2f5f8deaee947d5e2a941b319d52',
    'web/scripts/credit-conditions.test.cjs': 'e4b70a3deca01433f9a541f8d69bd9cc9fcbc04f',
    'web/src/components/today/CreditConditionsDetails.css': 'cd4c4e8e641c1dc909b5d834370919174c4a88f7',
    'web/src/components/today/CreditConditionsDetails.tsx': 'f71ace8394a6d2687aafb2f7da666801710591ed',
    'web/src/components/today/WarningConditionsDetails.tsx': '27c523ae62a8a365143bfd728cbfbf1aede8f505',
    'test_argus_warning_conditions.py': 'f5e93fb949d11721829e0f00930d9c72aa0da84a',
    'argus_warning_conditions.py': '18ef85b018b329895d25a66673e3f77057db817d',
    'test_argus_jgb_auction.py': '4a3e3565b99b6b3e87d21024a4706a65a7ca89cf',
    'argus_jgb_auction.py': '7e3294784048977e0b8c1ace5a7bc6d5c5202fe5',
    "docs/ops/recovery-phase-a-measurement-core.md": "e9ce722983325daf71a9ec1c0c106ec178cd25ba",
    # Bound local forecast read receipts; no new remote storage or authority.
    'argus_future_map_cache.py': '6320d47d3b49d384f3f57522c364ddc2a77e784a',
    'test_argus_future_map_cache.py': 'a58a14490c087fa96d1a1914145f1d2bd1799f21',
    # Fixed local archive measurements, admin-only; no raw records.
    'argus_archive_health.py': 'bfe9b4143f25f74ef116b976d12be0abf4439f65',
    'test_argus_archive_health.py': '9f883cacfd8d4725dcb1bf2cfb7b80e20a4490f1',
    # the owner runbook
    'docs/ops/OWNER_RUNBOOK_JA.md': 'be966e270f8540710dfc025293812f485259d435',
    # the startup log visibility
    'test_argus_startup_visibility.py': '2f5ebb2e7909ff01b252280dddf56f089a8bc129',
    # the heavy tick serialization
    'test_argus_heavy_tick_serialization.py': 'f6b244ebf34477d9b974a56cd36cbd6df4efe4ad',
    # the acceptance evidence churn diagnostic
    # the second store-residency slice
    'conftest.py': '0a9d7cea1281e62a8ae1761f269ecc2b304dd627',
    'test_argus_v13_4_3_rss_retention.py': '384a21253e6632bdcdcdde246724a2fc659ab869',
    # the Settings identity card (v13.7.57)
    # the Settings identity card (v13.7.59)
    'web/src/components/settings/OwnerIdentityPanel.tsx': '5b606fb655dbad44a793e5c82e952473794b1589',
    # the Settings identity card (v13.7.59)
    'web/src/components/settings/OwnerIdentityPanel.css': '51affd51093aaac1aaa364aebe0d201629db0877',
    # Pinned backend requirements + full Python patch version (v13.7.57).
    # Read-only Render deploy diagnostics (exact reviewed contents; v13.7.57).
    # the owner-mode machine readers and the post-merge 4 GiB gate
    'docs/ARGUS_CHECKPOINT_V2_RSS_RETENTION_REPORT.md': 'de1dcfe52957ef040bc7a12e22a076e6819843ff',
    # the owner-mode machine readers and the post-merge 4 GiB gate
    '.github/workflows/smoke-test.yml': '23defa9e1badf709d1babce0392cbf7e8aacbb29',
    # the market store residency (v13.7.59 candidate)
    'test_argus_market_store_residency.py': '0461ce83cd33c82ea5e6cfd2fdfa49c55e3bbe3d',
    # the market store residency (v13.7.59 candidate)
    'test_argus_market_artifact_items.py': 'ebd38f5292c62b3c9533703f4c4b53c7667c9e68',
    # the market store residency (v13.7.59 candidate)
    'argus_market_artifact_items.py': 'e51801f916baec559ddfdd50b2d43bd9fca44247',
    # Pinned backend requirements + full Python patch version (v13.7.56).
    # Read-only Render deploy diagnostics (exact reviewed contents; v13.7.56).
    # Pinned backend requirements + full Python patch version (v13.7.59).
    # Read-only Render deploy diagnostics (exact reviewed contents; v13.7.59).
    '.github/workflows/render-deploy-diagnostics.yml': '7d8750603e9c9132d55a671ba7eb00acd60f99ef',
    'scripts/render_deploy_diagnostics.py': '232e235b15057b52754899eace7f847e54fd4344',
    'test_render_deploy_diagnostics.py': 'ffbcdda6f9c27aabff883e93bf73b03d7be550b4',
    # Allocator policy / bounded reclaim / resident inventory (exact reviewed
    # contents; v13.7.59 candidate).
    'argus_allocator_policy.py': '5a39a5da52a42fdedd9e1bb0e68b3d9a24fa4dcd',
    'test_argus_allocator_policy.py': '59c614ecdebe28458448957bd2dcc2a3a52b0884',
    'docs/ops/allocator-reclaim.md': '36e7f038294fcd2339c150e78de8f3470a91f7e7',
    # Market ledger artifact split + resident JP quote warm (exact reviewed contents).
    'test_argus_jp_owner_quote_warm.py': 'eb998f6e67dbfeb8bc65598521189618efd0de04',
    # Derived market artifacts outside the sealed checkpoint (exact reviewed
    # contents of the store module, its tests, registry and measurement budget).
    'argus_market_artifact_store.py': 'ef75da5116c9fdaf2d0305879eba9e29192b0820',
    'argus_recovery_measurement.py': '11943e22628b0728e9fcb118c149593a53c48727',
    'argus_recovery_registry.py': '5c43767361e05b3dea99b02605920c5fc3e9608c',
    'docs/MARKET_ARTIFACT_STORE.md': 'e2e994da953b12c42a95d67b4eaf9ab1a8c0b6aa',
    'test_argus_market_artifact_split.py': '9331909fab52e479dc63f869aba531ba26825668',
    'test_argus_market_artifact_store.py': 'f6c2d1c330b814666328b34d8939efea934d8146',
    'test_argus_memory_attribution.py': '5a85289dd029ca2af253324b53c50520b545b0d1',
    'test_argus_recovery_measurement.py': 'b7beb4b6c1915ddb2cfab0857f31a82cc5c5c832',
    'test_argus_recovery_registry.py': 'd1132e69768b5a9edf9bbf964bd8df476edda4b8',
    # Today boot console (owner 2026-09-28): exact reviewed contents.
    'web/scripts/boot-console.test.mjs': '5ebb40d93233f947959b8f6e16bf0559f0da67f8',
    'web/src/components/today/BootConsole.css': 'b1a9d4e6ef94f7c38418503f62a9b8e857f918da',
    'web/src/components/today/BootConsole.tsx': '55828d86e169ef8f1f5b26499503b414a040e437',
    # Legacy scanner-phase removal: tests and probe trimmed to the retained
    # contracts only (exact reviewed contents).
    'test_argus_v12_0_7.py': '6454678482b1817a29b1327fea60fc400223b3ed',
    'test_catalyst_source_authority.py': 'de1c722906e73381dbc70cdd1155978795db25f1',
    'test_provider_decision_authority_closure.py': 'a97c3d3b9272a3fceca1bd02c9200f59ed3194b7',
    'test_legacy_provider_source_authority.py': 'a10bedba576ceb32616133c773d2bb3fbbdb4f0f',
    'scripts/deep_memory_attribution_probe.py': '5dbd30561d196fb11931526feebe0d70e49d9094',
    'test_round2_macro_authority.py': '6221552476178b2dc2a256f93c24dc23e66fc7c0',
    'test_watch_quote_decision_authority.py': '2835f4173027dd48495d17e17bdba077f56eb83a',
    # Visible-page polling policy (owner 2026-09-28): exact reviewed hook
    # contents; cadence constants live in web/src/lib/pollingPolicy.ts.
    'web/src/hooks/useAIJudgment.ts': '8067fe40044a6437b6769312c10a659da4437790',
    'web/src/hooks/useActionLabels.ts': '6325e62b70bf146aa21e35bc78d805ea8e2a465f',
    'web/src/hooks/useCryptoWatchlist.ts': '4d61abd4f60a87ad8381e9f3fbc1cfeac0380335',
    'web/src/hooks/useDownsideIncidents.ts': '21582db6e97d2874cddfb8b0e907e7fc7b9e7ea5',
    'web/src/hooks/useEventRadar.ts': '9cc2218fc45ec31ee7550b603975e0756865630b',
    'web/src/hooks/useFlowAttribution.ts': 'fb63ab7210f625080b253f1984b478742ed66a8a',
    'web/src/hooks/useFundNav.ts': '55f88dc11dc75ad83e3885a774b133a95ae334f3',
    'web/src/hooks/useMarketLedger.ts': 'aea7e042e2fb69f7a24293b9e1b2f6030726ee9f',
    'web/src/hooks/useMarketRegime.ts': 'f11af5359eb4d2971028e6e85e4870dcf67a133b',
    'web/src/hooks/useProductionBackendIdentity.ts': '738c79e701c8da1e6b823a7d330003513bda9c7f',
    'web/src/hooks/useRatesSnapshot.ts': '611c6d72b2d23f0994faf2d0d448247ffd3627b9',
    'web/src/hooks/useSupplyDemand.ts': '4525a9d9b2ce5f653732f37b601a3e21409827a1',
    'web/src/hooks/useUSWatchlist.ts': '412eff2cca4f43727be47e6a091f5cdb6b8c0db9',
    'web/src/lib/pollingPolicy.ts': '05a86fd45c49f96f0681ecb48d61f3e3c825a0a5',
    'docs/RECOVERY_MATERIALIZATION.md': 'af222d7a64b801dce147daa9a3b6ddc75def0572',
    'test_argus_recovery_materialization.py': '87fc8de5a051024375af5fcde0b50867aaf2dddb',
    'test_argus_recovery_measurement_storage.py': 'ed5e5b9a8ab0e4bc42c396b99e5bd239b58965f2',
    'docs/ACCEPTANCE_FAILURE_EVIDENCE.md': '2f425f275db6065af5acaa5584d029d9d4771289',
    'web/scripts/business-failure-evidence.test.mjs': '6df1cca2b9d6962b281a8adb6becc2fb0678efae',
    'web/scripts/owner-artifact-workflows.test.mjs': 'e5cbf535944796d649ebd50402c36a567f3cf944',
    'web/scripts/owner-artifact-envelope.test.mjs': '0019b7dceebaade7d7f2023a037f687de2c58a85',
    'web/scripts/owner-artifact-envelope.mjs': '2029bfd71890ac6c6717d3f5e360ba74fb2974bf',
    'web/scripts/owner-artifact-browser.test.mjs': '645350049829f7d6f4377158787366776fe90399',
    'docs/OWNER_ARTIFACT_PROTECTION.md': 'c380ea1bb6877182168cdf437987a0f8361a9fa0',
    'web/src/lib/pwaIdentity.ts': '07dae9d8750dbc85cfc2b004076b2cc5e29f1f57',
    'web/scripts/pwa-identity.test.mjs': 'c13231bd7ae66e55fe871a894a8323b93fc06a08',
    'web/scripts/owner-today-https.mjs': 'ed255cbd79454f84d2a6b5d3fa421c6198c8e955',
    'web/scripts/owner-today-fixture.py': '435727b6703437a46c3ba1bf8fbb62a8cb2b7849',
    'web/scripts/owner-today-browser-preload.mjs': '860cd4ab1e75151d35e82939a30d1abb6c0a5b39',
    'web/scripts/owner-pwa-migration-acceptance.mjs': '7020efef03895e2df2360d64ebf279248e39307b',
    'web/scripts/owner-passkey-recovery-acceptance.mjs': 'f717870c9f89491038a2ad05485f1f0632315ef0',
    'web/scripts/owner-mode-consistency.test.mjs': 'f83f34df8df77e71c02e7692a85be3d0499210d5',
    'web/scripts/owner-mode-consistency.mjs': '92be2022893323b439ae4e45da2bec8759bd0102',
    'web/scripts/owner-browser-continuity.test.mjs': 'c35f8a640e58a5b241a5d43aa62e518c0d73ce78',
    'web/scripts/owner-browser-acceptance.test.mjs': '7656812575169029245e999ef1c488c61cc7636b',
    'web/scripts/owner-browser-acceptance.mjs': 'f727af1bb5d1fc8f6715e4941c002ac8f5280a2f',
    'web/scripts/owner-auth-reader.test.mjs': '62d72d20123bd259d756c0b7378d48d06c98099b',
    'web/scripts/owner-auth-reader.mjs': 'a968463078f09d0245af81ca619dc2d48ba2dc00',
    'web/scripts/owner-auth-reader.integration.test.mjs': 'ab2158287b5fb12d7401fac523e605f4116ecd27',
    'web/scripts/owner-auth-reader-fixture.py': '087a683178544247455292c4e1bc7895272a2db4',
    'test_warm_protected_reads.py': 'a98c373cc722b91de8aa129e4abb827d2c4d1deb',
    'test_owner_auth_reader_contract.py': '1d1912635a35ce91e05f720f69b15f861ae5e29f',
    'scripts/warm_protected_reads.py': 'c27f364d0809b3d3538d474176f530d605c22af8',
    'docs/OWNER_TODAY_HTTPS_ACCEPTANCE.md': 'b84ae41e534fb84314e8e4f9279ae300803e0fe9',
    'docs/OWNER_BROWSER_CONTINUITY.md': '3c729f6024df2d90c21601cb59b989e51dcc5364',
    'docs/OWNER_AUTH_READER_MIGRATION.md': 'fb99b3d02f98e06a0f0aeb6919f19ca8e764d48f',
    '.github/actions/warm-profile-seed/action.yml': 'eda05275ed6f5f0eb86d866c15022535194cd5bb',
    '.github/actions/warm-profile-consumer/action.yml': '12934bafbf41522ba487c3b26328f74276dfc732',
    # Exact opt-in owner authentication, UI, backup and regression candidate.
    'argus_owner_auth.py': 'c9899c81ef8c016475db3ac408a54139b6f2b10e',
    'docs/ops/owner-server-auth.md': '42e7837b0cf4e978ed1f13260e08ed1ebad8027b',
    'scripts/owner_auth_backup.py': 'ce700f026cecfddc611cb0a310782856c0aeeb37',
    'test_argus_owner_auth.py': '8d9e246a7820aa75810ba2aaee208549a9076b02',
    'web/scripts/owner-session.test.cjs': 'bd39910bdc84b9c1dac5c1b94819409a886db342',
    'web/src/components/OwnerAccess.css': '711268ba1b8478611e939f7cfecfd822c012ff44',
    'web/src/components/OwnerAccess.tsx': '7e7d21730077f3204ba14db17dde1285712c623b',
    'web/src/lib/ownerSession.ts': '7f0e547cebb19245e9a2d6be3b031c209aa15f16',
    'docs/MACRO_RESULT_RECEIPT_MIGRATION.md': '131e4784bd6be96daf0c9dda4b318735840cdcba',
    'test_argus_macro_receipt_boundary.py': 'cc215726c28c6a95e17a18797d11cbe0c7c7b414',

    # Exact regression for releasing decoded checkpoints after final verification.
    "test_argus_checkpoint_reference_lifetime.py": "16b316acbfaff5ba9265f38251888a9b331a3a70",
    # Exact navigation-read recovery and fail-closed regression coverage.
    'web/scripts/warm-profile-runtime.mjs': 'd9a07d4103109ee92f8cfdcf86c25c8e9e83db05',
    'web/scripts/warm-profile-runtime.test.mjs': '07935360729d30d689156113345ab2a0c72a78bb',
    # Exact regression coverage for canonical record-sized asset hash encoding.
    "test_argus_normalized_hash.py": "2042898101a72400f878a006233720b848bff70d",
    'argus_memory_attribution.py': 'a3e67c469b4014a7d7969e1ba2270c30c262e3d1',
    'docs/ops/checkpoint-phase-timing.md': '1d82cb8f29f26a6f351e628a3d97904382b62334',
    'test_argus_checkpoint_phase_timing.py': '31edce29020fa25091ed78ad4dceaa6719ca0c2a',
    'ops/imports/acquisition_20260920/ACCEPTANCE_CRITERIA.md': '918375dfb7c134b0792b401b90356178635e5f1a',
    'ops/imports/acquisition_20260920/source_registry.json': '9d843748819442f1d8650135f768827df9392f7f',
    'ops/imports/acquisition_20260920/data_contract.json': 'f0a1b3f58a4d25d399d6048a6d1e9e02b63f0354',
    'ops/imports/acquisition_20260920/provenance.json': 'd720c7898b1fcfb23eae4959c1fb8403d574e665',
    'docs/V13_7_ACQUISITION_PACK_ACCEPTANCE.md': '6857081ce69e53bca54d900562800b54e4384897',
    'scripts/import_index_valuation.py': 'bd9278e7a166855aff8777cb41aa1628bcd07420',
    'test_jp_market_acquisition.py': 'c24f9f07a5d0cbcfaf054571aa4ea2ea14a7f7c4',
    'jp_market_acquisition.py': 'e6fd4f551488e85aba47877161aff75cc0f3cee2',
    'ops/imports/README.md': '2ebbb60f1dadaa9171c5370ca0b56f962ff4ad07',
    'web/src/components/today/SectorHeatmap.css': 'df03c8879cd667ad4e580a9b4044222ab4940e2e',
    'web/src/components/today/SectorHeatmap.tsx': 'a61f94540ce3331ff610f9b605a5c803c2d9615b',
    'test_jp_sector_heatmap_api.py': '4b93b1bd5fa1eed37baff43912b3a86cbd9f00e9',
    'test_jp_sector_heatmap_runtime.py': '3bb33a56d1305e1f5daac3e804f62ddb93099de7',
    'test_jp_sector_heatmap.py': '3b9b2f6426d02ea650e1a06a9514f7aac0614501',
    'jp_sector_heatmap_runtime.py': '8989bbfaf6a0c186c9f31ba761d2e2a4f72a1d9e',
    'jp_sector_heatmap.py': '8879e3be3361dc8db98d3ab279ba229580314a8f',
    'test_argus_material_translation.py': '82e51392f106147a83b6d50a4c8d22b221c6cd17',
    'test_argus_queue_v1152_backend.py': 'ec3d8c65c5b48755539e0dfdc0f93ccf6362cfb1',
    'test_argus_shared_bridge.py': 'd446357ac096b172b7ad9f6d4a691844821d9fff',
    'bridge/README.md': '3e0a861e1e4bad426b10084fba4420645ad227c9',
    'bridge/bridge.env.example': '80d41177ef645ac1aede0354118717d1f482e488',
    'bridge/moomoo_push.py': '5268c303608bad317a6e47bbe891a64860959674',
    'test_argus_saved_overview.py': 'a0a24d21fa9d37ee44d3e69a9e2991b3dbbe910a',
    'test_argus_overview_policy.py': '3051e457321f71c6e7a4ba1e9ce34179e42a0877',
    'argus_overview_policy.py': '337719c05fb14cc10168cb15235c6694c8cc4982',
    'test_jp_market_feature_delta.py': '5cf423e0f9514fa1a87841277adc4b50ea0ad035',
    'web/src/domain/watchlistProjection.ts': '36b5e0c3eba3a67ce9fec128f422ce3af89498cc',
    'web/scripts/watchlist-retirement.test.cjs': '6718c86f516c1162a62d49b008abdc93403c0dee',
    'web/scripts/positions-risk.test.cjs': '602f5d856f2e12f4088df04ced74de4ae35f2b32',
    'web/src/lib/tradeJournal.ts': '149dec98cbf3d17e9860e235c91c28248aa6c2d1',
    'web/scripts/polling-singleton.test.mjs': '7b3bf5190ec5091ec4decbd6ba362e46fd8b1356',
    'test_argus_institutional_backend_v1160.py': '3e386ec40d9ee1df29976331e565404e269a515f',
    'docs/V13_7_SHAPEUP_REQUIREMENTS.md': '2671df4f78c2e1b7c7a2538e81d8df21926ba17d',
    'docs/V13_7_SHAPEUP_ACCEPTANCE.md': '685f1e1d700acc4cc3547efc6c94d8aa5eb10225',
    'test_rules.py': 'abd12bdef22d6aca378aa56cb3320cd905dfe6a8',
    'bridge/trigger_closepin.sh': '83ee01384660bb8799a863e080021a7fa35c1e3d',
    'scripts/run_breadth_freshness.py': 'bc7a6d739d264e4eb53a830cb9c24e71852faf8d',
    'test_breadth_freshness_workflow.py': 'e8ed1942175b75416caec8711363cfc771b90e3d',
    'argus_tick_durability.py': '591508252711cdef416c821ab157d163cc2a1741',
    'argus_jp_fiscal_monitor.py': '3584e845b3c66c2ebdbb41aae6e8b3bfd9866117',
    'argus_jp_fiscal_runtime.py': 'b9863be1c35dc22655d5d86f94911b1061f8a9ce',
    'argus_jp_fiscal_sources.py': '275738feebfefbc7cef3be1442f00d1e3d264bde',
    'docs/V13_7_JP_FISCAL_MONITOR.md': '58498e9819208825f203c37acff3d5c33c473dff',
    'ops/fiscal/cao_20260730.json': '72b7f9ded706ebf1aa9ae92ebb4396b8bf055ae6',
    'scripts/extract_cao_fiscal_table.py': '7b274ad6a393577802e0c6efb0d09882c244df32',
    'test_argus_jp_fiscal_monitor.py': 'c15814b4a0ca8f0c38e137e882320b0d377315e5',
    'test_argus_jp_fiscal_runtime.py': '947869d77381314f4bd213995381b597d4821393',
    'test_argus_jp_fiscal_sources.py': 'd0fb62aef16b6a14705ab67ba99c15f924f5d4c8',
    'web/src/components/today/FiscalEnvironmentDetails.css': 'c5830b9d9414c8b7fafb69b5fa4f7d4a0db83700',
    'web/src/components/today/FiscalEnvironmentDetails.tsx': '50dcd662a46242f1ea1ba9f073bd4d1e5a73155d',
    'web/src/lib/revealNewsArticle.ts': '807735f5bd95556ed64af7019cf0b3f26608a07c',
    'web/scripts/news-delivery-grouping.test.cjs': '739f9a1820dc6fe269c59bd8bf5e1bb3229620d9',
    'docs/V13_7_INDEX_ANALOG_COVERAGE.md': '905dca1b82c5c24ed1e7e11ce6278e8503221564',
    'test_argus_index_history.py': 'ce4a258925493926854d121d0d43e1f3559597e1',
    'argus_index_history.py': '4a1effcec3a6a72000ea938d515c2c7165be48e6',
    "docs/V13_7_NUMERICAL_RESEARCH_INVENTORY.md": "827158b6cc590cd7aebc60b8539806c50c82ef91",
    "test_jp_market_valuation.py": "12f285f91f6611d5bf6558066ff728deae08d293",
    "test_argus_index_research_cache.py": "276f27505aa1066cea06d3973a6cecdf92742eb9",
    "argus_index_research_cache.py": "d45ac4acba4e4907ac1c4d86801eddd4ccb53095",
    'test_argus_research_calculation_reuse.py': '0aec958de8cffbd8caca9e1e56c9c52dc3227cad',
    'web/src/components/today/NumericalResearchDetails.tsx': '51154691504cfeb1ed08891a450c9e746f161a95',
    'test_argus_jp_market_research.py': '8a05e5b7f1f514f6d16b3541fbf1d5c11484ccad',

    "test_jp_market_engine.py": "142cc381d94e879def14ee46bf107ae411ddbbd9",
    "test_argus_japan_valuation.py": "e7daf10f9e931db0492155b424ffd0d4745cfa2f",
    "test_argus_valuation_addendum.py": "504b211c101ffb1d987a11904d78fc876665f2e5",
    "scripts/verify_index_valuation_anchors.py": "b6520b17bcf79cb8376b12c975dc6f8d8010ba7e",
    'argus_jp_market_research.py': 'e8daeafb096ef5c9a8f54af2805540e7bcd78d1b',
    'test_argus_owner_dialogue_compression.py': '2cb55fe8e96b350d9d951401acf5cde43785b6c2',
    'test_argus_owner_overview_pending.py': '3bbebf3d717ad4d4f30e175d14fd2402e64396cf',
    'test_argus_analysis_history_compact.py': 'c275947ac6f4aeba15a6c2c9f3555b44b983bdf6',
    'argus_analysis_history_compact.py': '652324221dd576c1436bc59463e197ab85336cb2',
    'argus_event_prediction_results.py': 'dc3475083bfbed3df6ae49885667d0a5308385e4',
    'test_argus_event_prediction_results.py': '030f5233dd2e3fc0b31cc1b5d68a3ca2ddb75fd8',
    'scripts/export_event_prediction_results.py': '179bde75c50c32f426a42fffc117f2584c6e45a7',
    # Cost-first cadence: bounded material-event windows retain the official
    # result and reaction path while removing unchanged two-hour reruns.
    '.github/workflows/macro-event-analysis.yml': '4b77fff3c377df98c4baae6bb64963f0fe9ab9c5',
    'test_macro_schedule.py': '0a33bb9b772f9ef1ee036fa2f5e4e49cad21661d',
    'test_macro_readiness.py': 'd1348cbcc814fb28857bd42095007f355728cd5a',
    'scripts/macro_readiness.py': 'd9d736333960d220a5ce3fc55951abc901ea47f0',
    'docs/V13_7_REQUIREMENTS.md': '4531b8a7f358a4f14dbb5d3d6e86c481f9c3ac07',
    'web/src/hooks/useOsintInvestigation.ts': '857c494548acc4a7c6ccad7b55f027a6a46552b5',
    'web/src/components/guide/Layer2BSyncCard.tsx': 'fb0cd82fd3bafb05cff13ec4119bfb0f6d713961',
    'web/src/components/dashboard/OsintDeepDive.tsx': 'df633e3f5170da5d5eb653b7269460a46ece9baa',
    'web/src/components/dashboard/AddAssetModal.tsx': '4093eb05f4af697a86c20e51d9572b4d04602415',
    'web/src/components/assetDesk/AssetResearchPanel.tsx': '69d8e0ab11ff66008cfe0b76049e6699a08afe54',
    'test_argus_v12_3_1.py': '0b8efe11ced92e152f111096a44fdec5294b11cf',
    'web/src/components/dashboard/SystemHealthPopover.tsx': '9360fe75e73412502ae2c673914e56c3d8327a75',
    'web/src/routes/DataQualityPage.tsx': '722dac36f536d466edd90b57befdb63700e1c453',
    'web/src/components/common/TriangleStepLoader.tsx': '3408e291f4bf3cd0e357515ce89388da58352e9b',
    'web/src/components/common/TriangleStepLoader.css': '055ab6673461550f1cc0f38577da9e261a4bc647',
    'web/src/i18n/index.ts': '933221ee4ca1f3adccdb8ebf5c950419fe7ce019',
    # Owner-authorized v13.6.1 prediction-ledger continuity regression proof.
    'test_prediction_ledger_workflow.py': '70f4d9cd0f9324658fdd883428468dc6ae1e132e',
    'web/src/lib/assetMerge.ts': '486d7ecb06b35fef782a83be46121a856d82eb94',
    'web/src/hooks/useAssets.ts': '0a82da6958f58aaba4c3bd7659c2af2032b4e93f',
    'web/src/components/dialogue/OwnerOverview.tsx': '0856951dddd9ac23efdd4ca797a01fc859a9cc96',
    'web/src/components/dialogue/OwnerOverview.css': 'abbeb648911495be4ef4a62248d40c925ebffa8a',
    'web/scripts/product-integrity.test.cjs': '12ab62a39972e106fc7dde2e1c9c5709c5940c69',
    'web/src/lib/presentationIntent.ts': '8a8a77623c68d52e3767791a412aeb69d55b9253',
    'web/src/components/today/ArgusEditorialSurface.tsx': '641923465da60ba0bae89f1327a10bd6dd9791aa',
    'web/src/components/today/ArgusEditorialSurface.css': '97dca89b41a2b445440392c04b5ed49309545d24',
    'test_argus_presentation_intent.py': 'e79beae902a1382fae9e5ea3359e09301abf9733',
    'docs/V13_6_PRESENTATION_INTENT.md': '88d35d6f5f603628e7e89bae56308e16b7c76ea6',
    'argus_presentation_intent.py': 'a62e555b2e95762c55db7150a380fc6d81cc86c7',
    'argus_persistent_storage.py': 'c62ab9a1d6c5c2c273f93772115d31622b7f15e5',
    'test_argus_checkpoint_stream_batches.py': 'a3e03b9cb28f6f62b88096bf651ef4eef02d451f',
    'web/src/components/today/ReadingHierarchy.css': 'de8728db9522569115d5d1219e1907445bba7161',
    'web/src/components/AppShell.tsx': '039fee81ed187008fae6d51d09bafe7cd165fac5',
    'web/src/routes/BackupPage.tsx': '4a11002eeaaa8d70fc441c0a469ef0672df1ea72',
    'web/src/navigation.ts': '7a7750890d01570b25b174629f709cf0775df33a',
    'web/src/lib/webPush.ts': '5b7a764f23253019a882a1658de28ff2981c0501',
    'web/src/lib/ownerVaultReceipt.ts': 'bdfeb6b79dd52052ae051638869609d6cf74bf4a',
    'web/src/lib/ownerVaultAutoSave.ts': 'd5c382797e024265beb70baba4a9f1aa0df7d97c',
    'web/src/lib/ownerVault.ts': 'df5d6d6331a029790ef8030f6a265140bf205f1e',
    'web/src/lib/ownerRestoreGuard.ts': '53e425d51bb10dec6e53a584bc0bd6f5fb35b953',
    'web/src/lib/backupSafety.ts': 'c7ef1e0e4b44c4b4fc4bcb8bb2cfb36effc05a09',
    'web/src/lib/backupMeta.ts': '908c1801a85b9b392bc58043046a9411d7c73703',
    'web/src/lib/aiUsageView.ts': '033d8391844e4fa00f80945858a483b0c98393bf',
    'web/src/components/settings/WebPushPanel.tsx': '8b0d2ae5fd1709b43225d5aac9ffd50daa4776fe',
    'web/src/components/settings/WebPushPanel.css': '00b2bef993a8eca959afedbf2015796b5746e724',
    'web/src/components/settings/OwnerVaultPanel.tsx': '4d58dcdafe16f850afb8590550a926855fe6402a',
    'web/src/components/settings/AiUsagePanel.tsx': 'def889bdf64a269ed340a1aac1fd4f927abff278',
    'web/src/components/settings/AiUsagePanel.css': 'eb215c910039c200f8b5fb01287672f3f4eb6376',
    'web/src/components/dashboard/PortfolioSyncCard.tsx': '2f1caeac828a2044ab1c54c5d062683f69b57bf4',
    'web/scripts/web-push.test.mjs': 'ee3c1d52fe77c392f7b81b7906d432075eeaa336',
    'web/scripts/owner-vault.test.cjs': '2458ab4b91f044bdc69fb6894705cd949af8ffbb',
    'web/scripts/owner-vault-legacy-isolation.test.cjs': '823ff818302f2fe605e50aefb22ca4169ada4de9',
    'web/scripts/owner-vault-auto-save.test.cjs': '7181233ba2be7d1cd5111b8c11386b545e511c29',
    'web/scripts/owner-restore-guard.test.cjs': 'a6711358fc81ad10afaab52af2b118f79133d7ce',
    'web/scripts/owner-protection-consistency.test.cjs': 'f6365d9edfda291084bc17ee05e8d2499bc2774b',
    'web/scripts/lean-surface.test.mjs': 'eb36b36a5fa961b9371eab5947c042cd4ebcdc70',
    'web/scripts/ai-usage-view.test.cjs': '558e8ef36130e5a59e26f8973176ee2ce741db8a',
    'web/public/push-worker.js': '8f6d750dfa8555f9c70a523970b84f535cfb6c23',
    'test_argus_web_push.py': '4e4981c7d9faea8cd7ba3674765e5f29024b8740',
    'test_argus_owner_vault.py': '64c3c8bec19581962309873e1b93fb31cdc2cbe2',
    'test_argus_ai_usage_view.py': '729a3e9155a2106069ad68d8b9efb590ab10f3a9',
    'requirements.txt': 'c386fa3dda67a5fa3f25752b87de62954fa8116f',
    'jp_market_valuation.py': '6a593c2da9978d296c1f3f2667cc1a1d54639fb7',
    'docs/V13_6_INDEX_VALUATION.md': '86f949af07f9cee61e570dc11d3062542c832269',
    'argus_web_push.py': '9b25c72787d714b102150a3ded9cb3d1467e7de7',
    'argus_owner_vault.py': '9c3d105716b1115a205bc69dbbbd18e3a7356457',
    'argus_ai_usage_view.py': 'cd86138feaaa5f61a305b2eaa4e74f2b8de3b163',
    'argus_ai_usage_runtime.py': 'a547929955acabfd3ae74d3cbd9224f1448d2862',
    'argus_analysis_history_backup.py': 'f011bf50f23c32554ffd2c55dd003086ac434bc4',
    'argus_explanation_contract.py': 'd94f5c5582d1e6a88860f97b5bc6e9575199faf4',
    'argus_owner_dialogue.py': '1508912a0e42683b57fc595b9c15d46ddb3f27f0',
    'argus_owner_dialogue_api.py': 'c678caea1d063acf68649706d67bb5916d8f2712',
    'argus_owner_dialogue_backup.py': 'b8cd7af3cd09188889e82ed92b0978117f62fa35',
    'argus_owner_dialogue_recovery.py': 'f975e33adf0691f3e44c3982b3438da89a464a35',
    'argus_owner_recovery_diagnostics.py': 'cf4e58afa904f2006135b966b396cb76105363c4',
    'test_argus_owner_recovery_diagnostics.py': '8d827b16de376093c72c7c236595369244f484cb',
    'test_argus_owner_dialogue_historical_contract.py': '081d12269d80978873ace28f2aa2805deb8119b0',
    'test_argus_owner_context_bound.py': '5adfbbc73c556ee1b57650364f830e84643a9334',
    'docs/operations/registered-overview-input-bound.md': 'ddd1fff0787078a9d3d77fac9f73dd01eca8591a',
    'docs/operations/owner-dialogue-archive-contract.md': '5f41cfb5d563cabe8aa8b96766efca479d97b368',
    'argus_owner_dialogue_store.py': 'c6254585907ba285f93451f5f22c9b6ed3735d1c',
    'argus_subject_materials.py': 'b10f4a526ccfa0aa0c31675568e7cace5af6ce3a',
    'docs/V13_6_AI_USAGE.md': 'f455ad3d0a366f2fad38564bbea7bc4e6bbf3856',
    'docs/V13_6_MARKET_INTERNALS.md': '3325050ada139f0ce5d73282ee54527963b65d46',
    'docs/V13_6_OWNER_DIALOGUE.md': '6363817a4c2378931c8ba2fb9f30dc3fd691ac21',
    'jp_market_internals.py': '5dc96759265e46e5fbf38e28f82e75160112902c',
    # PR #459 owner-approved GPT-only cost-cap regression coverage.  Keep the
    # exact reviewed blob pin; future test edits require separate review.
    'test_argus_ai_usage_runtime.py': '4b765dd3c8dde089634331897eb9d7010404feec',
    'test_argus_analysis_history_backup.py': '6eab4f89f70f19b77302a5151b6be675d72ee8b9',
    'test_argus_owner_cached_inputs.py': '886a899bad0cc448e97d99e756e769dc68ad6824',
    'test_argus_owner_dialogue.py': '9464f6fa2f47140b01ef9919ce4cdc1392fa5d20',
    'test_argus_owner_dialogue_api.py': 'cbced13c229e840f97c2a10c787ff229be655a21',
    'test_argus_owner_dialogue_backup.py': '859b3d6bc77e878c2cc3b00622d07ebd1edfba8e',
    'test_argus_owner_dialogue_recovery.py': '5f35697d071ef4c329c4e4ff3123cc5bff29950f',
    'test_argus_subject_materials.py': '1c95e23a668844133b59d8b4488126039f367783',
    'test_jp_market_internals.py': 'a2796008338bd41c05d5caceecb85fb8190e9ebf',
    'web/scripts/pwa-recovery.test.mjs': 'd2fc2ff86480cb685328e1341e61d4415285d8a6',
    'web/scripts/shared-market-context.test.cjs': '4f838a348ff036356ba3257f78c2be35d63a7588',
    'web/src/components/dialogue/OwnerDialogue.css': '99f542e0fc1391a58a1cb60ac1c5bec249fe9a28',
    'web/src/components/dialogue/OwnerDialogue.tsx': '3e67e5f0d1489e72c999b5fd17dba36b50836246',
    'web/src/components/today/MarketBriefCard.tsx': 'ae35d95073f7dbfd5db514bc871bfa64dff71559',
    'web/src/components/today/MarketInternalsCard.tsx': 'e3b6462e6754210984cf1d7fc09ccc34a9eee6e6',
    'web/src/components/today/SharedMarketContext.tsx': '68e73cbc85765157bd5d09d773bbd83abc994ab0',
    'web/src/lib/marketInternals.ts': 'c9df9fe130a956dc08285542e0118c34938eb164',
    'web/src/lib/pwaRecovery.ts': '038fe1dc3e55433a0f72e8a06ca1701176155438',
    'web/src/components/today/MarketAnalysisHistory.tsx': '52feccc90676804d82aecdb434ee1e85298044e2',
    'test_argus_analysis_history.py': '70d81626d834d2d2de311ec5d3a3e060f72b8e36',
    'argus_analysis_history.py': '555d70b0c972cf34a201c1f08a6877efb73cb5ef',
    'test_argus_market_ledger.py': '916ad3a1ff62aa1afaef857947c7fba3c2c860d5',
    'argus_market_ledger.py': '86b3b19a3d969657189e959fb64f491dd68e91fd',
    'jp_market_positioning.py': 'b750d8e6cf553572510bcde9b2cbb0485c12c340',
    'test_jp_market_positioning.py': 'e0e9dd7b5e75ca2a11f6494c6a08d2e7bf269703',
    'web/scripts/jpy-position.test.cjs': 'efa12f4a91bdc77c5d32ee7b47b291e427822432',
    'web/src/components/today/JpyPositionCard.tsx': '5830fe52fb919b210b76b600a1239054a4534da2',
    # Owner-authorized staged analysis delivery; exact tested file contents only.
    'argus_ai_usage_receipt.py': '272e2a780d26a65917210df416e6546eb1c441dc',
    'argus_ai_usage_store.py': 'bc0ccd94eeb2b601da72ecb4a847c8ba3bbf07e1',
    'argus_macro_event_store.py': 'bf314de6ca6400cb3675b99e72a97e5c3ce6268e',
    'argus_macro_results.py': '2f966a0fa596002401a33853934a7584d2167bb3',
    'test_argus_cpi_display_rounding.py': '1615a9459bf8763a1bba6978b46c8f895271a1db',
    'docs/V13_6_ANALYSIS_ACCEPTANCE.md': '1eec780bbdf73a3120cf2cf3ba7c0df16f68f4d9',
    'docs/V13_6_COMPUTE_CONTRACT.md': '4ad0e52d419c261b24be8775d9c635bd310e9417',
    'jp_market_analogs.py': 'a516a80e810babdf77d2193a380487925df93550',
    'jp_market_dynamics.py': '36624677a01861c4adfa706e4d5b9dfa405212dd',
    'jp_market_events.py': '9798f7172c58c3d94748641d4ca67fd4dde6f4cf',
    'jp_market_features.py': '2e6ad38410433566926666b4aabc7946d9e25519',
    'jp_market_price_paths.py': '6873c0d0787b1febdd4623ecbe44c9739e34dfeb',
    'test_jp_market_current_per.py': '0ee8c8c8f6fe2631dccd7e829abbfdc673503209',
    'jp_market_source_adapters.py': 'f5950ba0ff80f98b8a121cfd08d5eef691e81af0',
    'ops/calendar/jp_index_sq_2026.json': 'd55cbf1e1362d4d86b21fe413cc2de35b035bd62',
    'test_argus_ai_usage_receipt.py': '00d50f40807d5eea8e149115e1664272b4e4408a',
    'test_argus_ai_usage_store.py': '03dce630d6b901cc3e4277c78a7a241b2fac724a',
    'test_argus_macro_result_revisions.py': '4fcde191aed5e76614c47604d193f916b4467dd8',
    'test_argus_macro_results.py': 'af14053e8eeb4fb3962f1a5cd1cfdd620f61f975',
    'test_argus_unified_brief.py': '83167a69eef2a9c7feaf8a99735c66f0a8be1c23',
    'test_jp_market_analogs.py': 'eebf74ab91de195eaed4587dd4f08bf384f17b30',
    'test_jp_market_comparison_runtime.py': '5661ce8d69b9c630b7685ac98c92d4ca6b369b24',
    'test_jp_market_dynamics.py': 'dab9901948bb7c6ab339ee5d4b7a8244eeb79cf6',
    'test_jp_market_events.py': '7b1fa0c860980bf5a493cfb3d25c13191e04b8ab',
    'test_jp_market_events_runtime.py': '7c48758326ab15df5c35790e68a3016dfa887d79',
    'test_jp_market_features.py': '9255e905406bb42aa9138cb06abd0193ac005753',
    'test_jp_market_margin_runtime.py': 'ed7d00fc1dab62190b682de32bdf72cb82666645',
    'test_jp_market_price_paths.py': 'abb27d1d239f11588eb1ab73713d766edbf7db1d',
    'test_jp_market_source_adapters.py': '116bf3c3481dd1f9d62f5b42d66fe37d3b109c95',
    'web/scripts/japan-market-comparison.test.cjs': 'fe5878c392b69460e2183f3e912b15af78d24ac6',
    'web/scripts/japan-sq-calendar.test.cjs': '41fc84761bab22b8218bb5c1347767521472a2c6',
    'web/scripts/macro-result-details.test.cjs': 'b2bcdb290db61a0ef8d8ffcd090a55e5020e10a1',
    'web/scripts/margin-dynamics.test.cjs': '52f4a8dbd70faada9c31f80446594dbebb68a9da',
    'web/scripts/market-brief-response.test.cjs': '2f12d1581d7fa489b17199632d940a185eb8d1b9',
    'web/src/components/chart/JapanMarketComparisonChart.css': 'ca74feef5672ef3184d89cb3a38d9e41f988e409',
    'web/src/components/chart/JapanMarketComparisonChart.tsx': '4dc90a5df0a69d0a9ad7c5f1f2709b6c93cb1c45',
    'web/src/components/chart/JapanMarketComparisonPanel.tsx': '04595354741befd7fcf3473125068995699b0a22',
    'web/src/components/dashboard/JapanSqCalendarCard.css': 'a8bfb645823551f415e2d05e8f6721273c09083b',
    'web/src/components/dashboard/JapanSqCalendarCard.tsx': 'bf645a5a2e4ef7c48b9391df5a8f8d645f3ea64d',
    'web/src/components/dashboard/MacroResultDetails.tsx': '8428449ded5e6b9eab7ac4bd72983a40d500ed77',
    'web/src/components/today/MarginDynamicsCard.tsx': '4eb19a6f6ee8afeb78fdc83f584d50b9bfcde34e',
    'web/src/hooks/useJapanMarketComparison.ts': 'bab48b6cba7dfe404083392081a59b6b8cea29c7',
    'web/src/hooks/useJapanSqCalendar.ts': '57a9dbc42c781a7a2ac1f4939b9084e332dba82c',
    'web/src/lib/japanMarketComparison.ts': 'ffb594c1b6e487f8afcb9c8f0af5f9784dd69c34',
    'web/src/lib/japanSqCalendar.ts': '947b1c9121f7b6f8a5e7b501211b8b43449b329b',
    'web/src/lib/marketBrief.ts': 'dfdad90a1f0f1e72c031f9ce6010f619d9fdd89c',
    'web/src/types/japanMarketComparison.ts': '02e2d9abd7f879b4766e47325de6fd0a8e933ab6',
    "test_ai_cost.py": "e2e1a3094c0fe315993d027592de6e1db9a5b784",
    'web/scripts/news-polling-recovery.test.mjs': 'a5675fb01973b14712491809f7eb30c5814851f0',
    "test_argus_prediction_read_latency.py": "731d0705813a323169ba286315811cac5b06e0f7",
    "web/scripts/news-presentation.test.mjs": "a62dda2cc892b25d6c367a7433b253b8ec37ebab",
    "web/src/domain/newsPresentation.ts": "88361ceaf9b7da66ff5b6344e118d4707a8d6dea",
    "test_argus_ai_execution_settings.py": "5f0596eb8d2444bd545351d10dff9959df5760eb",
    "argus_research_benchmark.py": "0afebef7261abeb95da017f4b5aa327da55874a1",
    "argus_ai_gate.py": "d0e19fb4d25527e6f0ca70d73c8b21a41bc2a866",
    'test_smoke_cached_cause.py': '547735d7be278e5650341bd067b50c1fa87dd855',
    'smoke_test.py': 'e6c003c4d7b3c499744950b98457860f4bc71a77',
    'web/src/components/guide/BackupCard.tsx': '090ca8337fcffd09360dd6f77eb18f4c6678dbbe',
    "web/src/components/system/BackupStatusOverview.tsx": "522d4d126f581adc054af2543a1c4313850de9a3",
    "web/src/lib/vault.ts": "adfeb98a71f62ea7b368dac2c1becf8e32d144ac",
    "web/scripts/news-history.test.mjs": "ca77521b1d89cf30a278b9cf01f0bf3ccee8a371",
    "web/scripts/public-market-acceptance.mjs": "274a5e9020bbb2204ba6fe60554153ab2ce9e45f",
    "web/scripts/canonical-snapshot-selection.mjs": "c815eb02a4b36a60000e35f4dc2a833a855fb457",
    "web/scripts/index-chart-isolation.test.mjs": "70672a0958765b555da39f2df553672dd154933b",
    "argus_osint_engine.py": "f49f3c8cb2c4fd88bdffa499d9d8902ca711155a",
    "test_argus_v12_1_1.py": "8aa9fa50d531311f75cbb4642aae721e9af8ff56",
    "test_argus_v12_1_3.py": "8478bce3f5811d5331cc24c800412fee8b37e1de",
    ".github/workflows/ai-rejudge.yml": "34855601ba5565026499d1bb675a2d7900359af2",
    "test_argus_official_lifecycle.py": "94895d787c27281d6699182cce75a415c7ad896b",
    "test_workflow_http.py": "6b0382ee83f4a458fe14072b4e4cdfe5e1948159",
    # v13.7.18 owner-required Today consolidation: these exact acceptance
    # assertions remove the legacy four-index selector and its duplicate
    # outlook without relaxing the underlying research/truth contracts.
    "test_argus_v12_0_6.py": "36880cb9102ef2f2964ae4705cb33acb2f4c3a95",
    "test_argus_v13_1_1.py": "45f9a9adca9336098d1ee5bd856a0a5900106c15",
    # Owner-authorized v13.7 operating-cost reduction: retire redundant
    # scheduled workflows while retaining manual recovery and product tests.
    ".github/workflows/ai-rejudge.yml": "34855601ba5565026499d1bb675a2d7900359af2",
    ".github/workflows/crypto-watch.yml": "ec6f4b7dbdff8694df7df550c1beeaf4f5c323ca",
    ".github/workflows/mover-causes.yml": "5d56c701664ab08a9abf8dd7d43d23bab15a8387",
    "test_retired_background_workflows.py": "bbfe02c081353b142cde8e106ac619f67cec6dd0",
    # Owner-authorized Gemini retirement regression coverage. This fixes only
    # the exact Terra-only operational workflow test; later edits fail closed.
    "test_gpt_only_workflow_operations.py": "b048c5bcdf0d6b73a3e8eb955b9020d896ef1066",
    # Owner-authorized v13.7.47 Today consolidation: the live editorial surface
    # no longer duplicates the current five-day chart; archived editions retain it.
    "web/scripts/owner-functional-ui.test.mjs": "31a1a8f37c99c50b2a8735adbc845a08a68eb740",
    # Owner-authorized v13.7.44 surface consolidation: the standalone Alerts
    # route is retired, its navigation position is the read-only 13M link,
    # and legacy notification hashes resolve to Today. These exact product
    # files are pinned; any later surface change requires separate review.
    "web/scripts/lean-surface.test.mjs": "eb36b36a5fa961b9371eab5947c042cd4ebcdc70",
    "web/src/components/NavRail.tsx": "535487582e373291d132cdfa6a550a26aa11e8a4",
    "web/src/navigation.ts": "7a7750890d01570b25b174629f709cf0775df33a",
    # v13.7.44 regression assertions synchronized with the approved Alerts-to-13M surface.
    "test_argus_v12_2_12.py": "9aef4250a8a68e76dcda4ff8a079d04fed17cf9a",
    "test_argus_v12_rc.py": "d6d462465f7556f748ee0900e3f88820410e284f",
    # Owner-authorized cost reduction: the active-event reader shares one
    # lifecycle and pauses while the page is not visible. These pins bind the
    # later product PR to the reviewed, read-only transport semantics.
    "web/src/hooks/useEventsActive.ts": "46aa846f6f075a871d18173da0e08f395ae69b21",
    "web/scripts/polling-singleton.test.mjs": "7b3bf5190ec5091ec4decbd6ba362e46fd8b1356",
    # Owner-authorized cost reduction: the fail-closed visibility authority
    # has one visible-page lifecycle and does not poll while hidden.
    "web/src/hooks/useVisibilityGuard.ts": "326a15b0726df40e5e354225e6cbf2d84c2ff799",
    "web/scripts/polling-singleton.test.mjs": "7b3bf5190ec5091ec4decbd6ba362e46fd8b1356",
    'test_argus_wal_cursor_and_report_scalars.py': '21696065d68b3c488c22a2f26e9ec01cf8d4c69b',
    'docs/ops/wal-cursor-lifetime.md': '3837bb40b4ee79690e46252515ed8b0efffa5cd5',
    'test_argus_completed_runtime_history.py': 'b037bf4ab0aa8c7a32bd6c53dd39c675f79c9fa5',
    'test_argus_wal_cursor_runtime.py': '4b359d35f2c5e7c4b53fb090dd83bc6de368a3fc',
    'test_caos_explicit_ordinary_dispatch.py': '6d34794eb4a44752e2dd647cdc7850ef9f5c44e7',
}

AUTHORIZED_EXTENSION_PATHS = frozenset({
    # Bounded chart display publication and its regression coverage.
    "argus_asset_chart_cache.py",
    "test_argus_asset_chart_cache.py",
    # Chart refresh paths already included in the owner-approved PR #319.
    "test_argus_asset_chart_precompute.py",
    "web/src/types/chartIntelligence.ts",
    "argus_product_naming.py",
    "test_argus_runtime_naming.py",
    "docs/ops/paired-migration-admission.md",
    # Owner-authorized 13.5 stabilization: tracked collection completion and
    # recent-event smoke coverage; no trade or calibration authority change.
    "scripts/run_intel_collect.py",
    "test_run_intel_collect.py",
    "test_smoke_nfp_lifecycle.py",
    "docs/V13_5_CODEX_STATUS.md",
    "docs/V13_6_REQUIREMENTS.md",
    ".github/workflows/market-watch.yml",
    # Owner-required functional naming, explanation policy and data-preserving
    # migration. Formula/action parity is verified separately from name IDs.
    ".github/workflows/product-naming.yml",
    "AGENTS.md",
    "README.md",
    "argus_evidence_pack.py",
    "argus_market_intelligence.py",
    "argus_research_compute.py",
    "artifacts/round2-jp-market-engine-registry-coverage-v1.json",
    "artifacts/round2-research-coverage-v1.json",
    "docs/JP_MARKET_ENGINE_MIGRATION_STATUS.md",
    "docs/JP_MARKET_ENGINE_REQUIREMENTS.md",
    "docs/ops/round2-macro-convergence.md",
    "docs/ops/round2a-market-truth-prediction-ledger.md",
    "docs/ops/round2a-single-decision-authority.md",
    "scripts/migrate_analysis_names.py",
    "scripts/analysis_migration_restore.py",
    "scripts/product_naming_guard.py",
    "scripts/deploy_scope.py",
    "render.yaml",
    "test_render_deploy_guard.py",
    "scripts/round2_resource_probe.py",
    "test_argus_decision_spine.py",
    "test_argus_research_compute.py",
    "test_argus_risk_discipline.py",
    "test_migrate_analysis_names.py",
    "test_product_naming_guard.py",
    "web/scripts/single-decision-authority.test.cjs",
    # v13.5.65 (stabilization item 5): weekly JPX credit import, per-input
    # freshness on the conditioning line, stored-data notes.
    "scripts/jpx_credit_weekly.py",
    "test_jpx_credit_weekly.py",
    ".github/workflows/jpx-credit-weekly.yml",
    ".github/workflows/research-benchmark.yml",
    "argus_today_intelligence.py",
    "test_jp_market_engine_conditioning.py",
    "test_argus_notification_eligibility.py",
    "web/src/domain/deskCoverage.ts",
    "docs/V13_6_HANDOVER.md",
    "docs/checkpoint-v2-mapping-attribution.md",
    # v13.5.64 (release path): allocator bound split with normal-use evidence,
    "scripts/verify_public_candidate_release.py",
    # successor-sha acceptance, post-deploy warm for Recovery merges.
    "scripts/checkpoint_v2_mapping_probe.py",
    "docs/checkpoint-v2-mapping-attribution.md",
    "test_argus_mapping_attribution.py",
    ".github/workflows/backend-warm-after-deploy.yml",
    ".github/workflows/macro-event-analysis.yml",
    "test_argus_notification_eligibility.py",
    # v13.5.63 (GPT additional items 1-6): runnable BUY validation, desk
    # coverage reconciliation, event-AI run record, GPT-6 pricing.
    "scripts/reversal_buy_validation.py",
    "docs/REVERSAL_BUY_VALIDATION.md",
    "web/src/domain/deskCoverage.ts",
    "argus_ai_cost.py",
    "test_argus_macro_event_analysis.py",
    "web/src/components/dashboard/Dashboard.css",
    "web/src/hooks/useMacroEventAnalysis.ts",
    # v13.5.36 owner-functional correction: compact iPhone navigation, concise
    # Japanese news projection, source-diverse market evidence, and semantic
    # de-duplication of recurring long-end-rate conditions.  Investment and
    # calibration authority stay outside this list and remain fail-closed.
    # owner-authorized path set for interaction performance (off-thread
    # verification, idle-sliced device ledger appends, keep-mounted Today),
    # the name-selector Today UX, the compact Seven Sign surface, the
    # market-shock (Major News) pipeline, the Prediction Ledger workflow
    # correction (canonical steps before private-store extras + precise
    # diagnostics), the checkpoint-v2 capacity budgets, and the v13.5.x
    # identity. The accepted baseline was the LIVE v13.5.0 release; since
    # 2026-10-17 it is the first commit of this repository (the same tree,
    # without the earlier history, which is kept in a private archive).
    # Anything outside this list fails the release closed.
    # v13.5.36 SCHEDULED_AI enablement (owner 「有効にして」 2026-08-23/24):
    # bounded cost-policy mode + quarantine review. Decision authority remains
    # deterministic and fail-closed.
    "argus_cost_policy.py",
    "smoke_test.py",
    "argus_market_clock.py",
    "test_argus_daily_authority_calendar.py",
    "test_argus_d07_production_supply.py",
    "web/src/domain/glossary.ts",
    "web/src/components/common/GlossaryTip.tsx",
    "web/scripts/glossary.test.cjs",
    "web/src/routes/CommandCenter.tsx",
    "jp_market_engine.py",
    "test_etf_ts_cache.py",
    "test_jp_mover_tiers.py",
    "test_legacy_provider_source_authority.py",
    "test_argus_single_decision.py",
    "test_argus_market_truth_scanner.py",
    "argus_single_decision.py",
    "web/src/domain/singleDecisionAuthority.ts",
    "argus_market_brief.py",
    "test_argus_market_brief.py",
    "test_argus_market_brief_non_authority.py",
    "web/scripts/brief-non-authority.test.cjs",
    "web/src/hooks/useMarketBrief.ts",
    # v13.5.53 (owner 2026-09-04: 「仮想通貨も何も表示できていない」). The client's
    # crypto freshness budget was shorter than the delivery chain it had to
    # cover (a 90 s server cache over a source that is already ~30-60 s behind),
    # so every CoinGecko quote was rejected and every crypto row rendered with
    # no price. Correcting that budget — and the test that now pins it to the
    # server cache TTL plus the source lag — needs these two display-authority
    # paths. Investment and calibration authority stay outside this list.
    "web/src/domain/liveAuthority.ts",
    "web/scripts/live-authority.test.cjs",
    # v13.5.54 (same owner report, second cause). The desk row rebuilt the
    # crypto quote from `date` + `status` alone and threw away the source-time
    # evidence the payload already carried, so the ONE genuinely 24h-live feed
    # rendered as 「asOf <date> (日付のみ) · age 未検証」. This declares the
    # fields the payload has always sent; the LIVE claim still has to clear
    # classifyDelay's own age proof. Display authority only.
    "web/src/types/crypto.ts",
    # v13.5.59 (owner iPhone review): the pre-release AI-scenario line states
    # the cost policy that governs it instead of "waiting". Pure display text.
    "web/src/lib/eventAiScenarioNote.ts",
    # v13.5.60 (owner iPhone review 2026-09-07): the Alerts page becomes three
    # named sections with stable anchors (news-intel / asset-alerts /
    # important-events); the news section renders the same news-intelligence
    # and market-shock documents Today summarises. Display only — no action
    # authority, no new fetch loop.
    "web/src/components/notifications/NewsAlertsPanel.tsx",
    "web/src/components/notifications/NewsAlertsPanel.css",
    "web/src/components/NotificationPanel.tsx",
    "web/src/routes/NotificationsPage.tsx",
    # v13.5.61 (owner iPhone review 2026-09-07): one-button runtime diagnostics
    # (thread locations + memory phases, secret-free), a display-only cleaner
    # for digest mail headlines, and the closed-market cold fill test surface.
    ".github/workflows/runtime-diagnostics.yml",
    "scripts/runtime_diagnostics_summary.py",
    "web/src/lib/newsHeadline.ts",
    # v13.5.62 (GPT review 2026-09-07): decision evidence for every registered
    # symbol (pure batching helper), one plain quote-freshness line, the most
    # severe risk per symbol, the digest-mail splitter test, and the JP/US
    # forecast method table. Display and pure helpers only; no authority moves.
    "web/src/lib/decisionEvidenceBatches.ts",
    "web/src/domain/liveQuote.ts",
    "web/src/domain/positionExposure.ts",
    "web/src/components/assetDesk/AssetDataQuality.tsx",
    "test_argus_news_digest_split.py",
    "docs/forecast-method-jp-us.md",
    "test_argus_v12_0_8.py",
    # v13.5.54 (owner 2026-09-05: Twelve Data plan is BASIC, 8 credits/min,
    # 800/day; the ninth US symbol must not be silently dropped and the plan
    # must never be impersonated). Pure, provider-free warm-scheduler core:
    # rotation under the request batch cap, UTC-day credit ledger, market-aware
    # cadence, owner-authorized universe assembly, and symbol-free budget
    # diagnostics. scanner.py wiring travels separately through Recovery.
    "argus_td_warm.py",
    "test_argus_td_warm.py",
    # v13.7.62: the owner cancelled the J-Quants TDnet/Company Disclosure
    # add-on. Disclosures continue through the free yanoshin mirror that
    # get_tdnet_recent already falls back to; this pure module lets the
    # cancellation be DECLARED, so a lapsed entitlement reports as a decision
    # instead of a fault the registry nags about forever. It grants no
    # officialness: has_official stays false and confirmed_cause unreachable.
    "argus_tdnet_subscription.py",
    "test_argus_tdnet_subscription.py",
    "test_argus_workflow_owner_auth.py",
    # v13.7 index valuation proxy: the index-based EPS/PER reconstructed from
    # J-Quants constituent forecast EPS and Nikkei's free month-end weights,
    # labelled as an ARGUS candidate with its measured error; the official
    # row stays LICENSE_BLOCKED and is never impersonated.
    "argus_index_valuation_proxy.py",
    "test_argus_index_valuation_proxy.py",
    "test_jp_index_factor_changes.py",
    "test_jp_index_factor_watch.py",
    "ops/calendar/nikkei225_factor_changes.json",
    "jp_index_factor_changes.py",
    "jp_index_factor_watch.py",
    "scripts/check_argus_mission_timer.sh",
    "scripts/caos_watchtower_worker.py",
    "scripts/argus_mission_tick.py",
    "scripts/argus_build_identity.py",
    "ops/systemd/argus-mission-tick.env.example",
    "docs/ARGUS_REVIEW_FOR_GPT.md",
    "bridge/scripts/safe_public_bridge_status.sh",
    "HANDOFF.md",
    "test_argus_news_luna_shadow.py",
    "test_argus_judgment_model_sol.py",
    "test_argus_brief_materials.py",
    "test_argus_event_result_source.py",
    "argus_event_result_source.py",
    "test_us_price_stall_alert.py",
    "test_argus_news_i18n_v1151_backend.py",
    "test_usd_nikkei.py",
    "test_argus_cors_preflight_cache.py",
    "test_argus_tdnet_by_date.py",
    "argus_tdnet.py",
    "web/src/lib/webPushHealth.ts",
    "web/src/components/today/PushRegistrationNotice.tsx",
    "web/scripts/push-registration-health.test.mjs",
    "test_security_alert_push.py",
    "web/src/lib/cryptoIds.ts",
    "docs/ARGUS_AI_CALL_PATHS.md",
    "web/src/domain/lastGoodMarketView.ts",
    "test_intel_store_order.py",
    "test_production_release_manifest_workflow.py",
    "scripts/run_foundation_job.py",
    "scripts/run_formal_research_benchmark.py",
    ".github/workflows/publish-production-release-manifest.yml",
    "web/src/lib/assetPeriodGap.ts",
    "web/scripts/asset-period-gap.test.cjs",
    "web/src/lib/pushRecordLabel.ts",
    "test_argus_close_capture_20261113.py",
    "test_argus_wiring_audit_20261113.py",
    ".github/workflows/osint-check.yml",
    "test_argus_model_comparison.py",
    ".github/workflows/model-comparison.yml",
    "test_argus_openai_tier.py",
    "argus_openai_tier.py",
    "test_argus_overview_on_request.py",
    "test_argus_owner_dialogue_local_reuse.py",
    "test_argus_overview_refresh.py",
    "argus_overview_refresh.py",
    "test_jp_market_feature_cold_replay.py",
    "docs/operations/feature-history-cold-replay.md",
    "test_argus_presentation_citation_guidance.py",
    "test_argus_comparison_inputs.py",
    "argus_comparison_inputs.py",
    "test_outcome_retry_unittest.py",
    "test_argus_outcome_price_cache.py",
    "argus_outcome_price_cache.py",
    "test_jp_market_feature_pit_work.py",
    "web/src/domain/jpDelayedPrice.ts",
    "web/scripts/jp-delayed-price.test.cjs",
    "test_argus_jp_delayed_quotes.py",
    "test_argus_jp_delayed_rejections.py",
    "argus_jp_delayed_quotes.py",
    "test_argus_macro_calendar_2027.py",
    "test_argus_financial_receipt_hash.py",
    "docs/operations/us-macro-calendar-2027.md",
    "docs/operations/financial-receipt-hash-scheduling.md",
    "docs/operations/level-map-scoring-eps-reuse.md",
    "test_argus_level_map_scoring_eps_reuse.py",
    "docs/operations/analog-calibration-scale-scope.md",
    "docs/operations/collect-runtime-attribution.md",
    "test_argus_collect_runtime_attribution.py",
    "test_jp_market_calibration_scale_scope.py",
    "test_argus_financial_coverage_original_reads.py",
    "docs/operations/financial-coverage-original-reads.md",
    "test_failed_checkpoint_source.py",
    "scripts/preserve_failed_checkpoint_source.py",
    "test_margin_reconcile.py",
    "test_n225_official_backup.py",
    "test_earnings_reaction.py",
    "argus_earnings_reaction.py",
    "test_causal_event_memory_backup.py",
    "argus_causal_event_memory_backup.py",
    "test_no_made_up_prices.py",
    "test_intel_store_durable.py",
    "web/src/lib/learningReview.ts",
    "web/src/i18n/locales.ts",
    "web/src/components/assetDesk/AssetPortfolioCommand.tsx",
    "web/src/components/assetDesk/AssetNumbers.tsx",
    "web/src/components/assetDesk/AssetMarketContext.tsx",
    "web/src/components/assetDesk/AssetAIReview.tsx",
    "web/dev-dist/sw.js",
    "test_jp_market_level_map_stand_in.py",
    "test_argus_v12_1_6.py",
    "test_argus_v12_1_5.py",
    "web/src/components/dashboard/UnifiedAssetCard.css",
    "test_osint_owner_request.py",
    "test_argus_v12_1_4.py",
    "test_index_history_settle.py",
    "test_argus_v12_2_2.py",
    "test_brief_presentation_retry.py",
    "web/src/domain/ownerStockActionLabel.ts",
    "test_decision_evidence_web_pins.py",
    "test_argus_presentation_repair.py",
    "argus_presentation_repair.py",
    "test_market_position_check.py",
    "argus_market_position_check.py",
    "test_argus_ops_hardening_v1159.py",
    "bridge/scripts/request_pic_verify_code.sh",
    "bridge/scripts/check_reboot_readiness.sh",
    "bridge/opend.service.example",
    "test_decision_subject_n225.py",
    "test_argus_today_headline.py",
    "test_argus_nikkei_market_view.py",
    "release/v13-snapshot-readiness-contract.json",
    ".github/workflows/closepin-pin.yml",
    "test_jp_market_drop_alert.py",
    "jp_market_drop_alert.py",
    "test_cftc_weekly_catchup.py",
    "web/src/lib/nikkeiSp500.ts",
    "web/scripts/nikkei-sp500.test.cjs",
    "test_argus_downside_nikkei.py",
    "test_argus_downside.py",
    "argus_downside.py",
    "test_research_mesh.py",
    "test_argus_v12_2_0.py",
    "test_argus_v12_1_2.py",
    "test_argus_v12_1_0.py",
    "test_argus_portfolio_sync_backend_v1190.py",
    "test_argus_mover_cause_v1134.py",
    "docs/portfolio-sync-architecture.md",
    "docs/ARGUS_PUBLIC_PRIVATE_BOUNDARY.md",
    "argus_research_mesh.py",
    "web/src/lib/screenNotes.ts",
    "web/src/components/dashboard/EntityProfileEditor.tsx",
    "web/src/lib/todayJump.ts",
    "web/src/components/dashboard/SystemHealthLamps.css",
    "web/scripts/sticky-event-jump.test.cjs",
    "test_truth_ledger_benchmark.py",
    "test_moomoo_us_vwap.py",
    "test_moomoo_us_decision_close.py",
    "test_moomoo_us_fallback.py",
    "test_moomoo_us_symbol_search.py",
    "test_moomoo_us_daily_bars.py",
    "argus_moomoo_us.py",
    "test_moomoo_us_extended_hours.py",
    "test_td_bridge_cover.py",
    "test_argus_route_usage.py",
    "argus_route_usage.py",
    "test_allocator_handle_once.py",
    "test_ledger_first_receipt.py",
    "web/scripts/today-block-titles.test.mjs",
    "test_jp_market_level_map_supply.py",
    "test_twelvedata_usage_ledger.py",
    "test_usdjpy_tokyo_close.py",
    "test_argus_level_map_backfill.py",
    "argus_level_map_backfill.py",
    "test_storage_free_lamp.py",
    "test_argus_analysis_history_local.py",
    "argus_analysis_history_local.py",
    "docs/ops/checkpoint-v2-pre-merge-closure.md",
    "test_storage_orphan_cleanup.py",
    "test_argus_storage_attribution.py",
    "argus_storage_attribution.py",
    "test_storage_failure_diagnostics.py",
    "test_argus_level_map_acquisition.py",
    "docs/operations/level-map-input-diagnostics.md",
    "argus_level_map_acquisition.py",
    "test_bridge_lamp_restart_wait.py",
    "test_argus_us_price_quality.py",
    "argus_us_price_quality.py",
    "test_jsf_daily_retention.py",
    "test_jp_index_price_factors.py",
    "jp_index_price_factors.py",
    "__pycache__/argus_product_naming.cpython-312.pyc",
    "__pycache__/argus_persistent_storage.cpython-312.pyc",
    "__pycache__/argus_market_position_memory.cpython-312.pyc",
    "__pycache__/argus_analysis_history_parts.cpython-312.pyc",
    "__pycache__/argus_analysis_history_backup.cpython-312.pyc",
    "__pycache__/argus_analysis_history.cpython-312.pyc",
    "argus_institutional_intel.py",
    "argus_caos_source_universe.py",
    "web/scripts/comparison-references-only.test.cjs",
    "test_owner_decisions_2026_10_20.py",
    "test_series_small_fixes_2026_10_20.py",
    "test_history_capacity_check.py",
    "test_argus_analysis_history_parts.py",
    "test_analysis_history_v3_sync.py",
    "scripts/history_capacity_check.py",
    "argus_analysis_history_parts.py",
    ".github/workflows/history-capacity.yml",
    "test_market_internals_saved_once.py",
    "test_intel_feed_yahoo.py",
    "test_twelve_data_etf_source_time_authority.py",
    "test_official_events_track_resident.py",
    "docs/operations/storage-and-recovery.md",
    "test_intel_collect_resident.py",
    "web/scripts/few-analogs.test.cjs",
    "web/src/lib/futureLines.ts",
    "web/src/hooks/useFutureLines.ts",
    "web/src/components/chart/FutureLinesChart.tsx",
    "web/src/components/chart/FutureLinesChart.css",
    "web/scripts/future-lines.test.cjs",
    "test_argus_future_lines.py",
    "argus_future_lines.py",
    "test_checkpoint_source_sealed.py",
    "test_analog_research_inputs.py",
    "test_jp_market_recent_yardstick.py",
    "web/src/components/chart/MaterialReactionLine.tsx",
    "test_caos_scan_private_notes.py",
    "test_private_diagnostics_store.py",
    "scripts/private_diagnostics_store.py",
    "scripts/event_snapshot_read.py",
    "test_event_snapshot_read.py",
    ".github/workflows/breadth-freshness.yml",
    "test_argus_jgb_archive_original.py",
    "web/scripts/material-reaction-research.test.cjs",
    "test_jp_market_historical_reactions.py",
    "jp_market_historical_releases.py",
    "web/src/lib/seriesReconciliation.ts",
    "web/src/components/today/SeriesReconciliationCard.tsx",
    "web/scripts/series-reconciliation.test.cjs",
    "test_jp_market_series_reconciliation.py",
    "jp_market_series_reconciliation.py",
    "jp_market_positioning_schedule.py",
    "test_brief_required_citations.py",
    "web/scripts/owner-session-clock-skew.test.cjs",
    ".github/workflows/restore-safe-pages.yml",
    "test_ledger_private_cutover.py",
    "scripts/ledger_use_private.sh",
    "docs/operations/ledger-private-repository.md",
    ".github/workflows/vault-sync.yml",
    "web/src/components/today/IndexFactorInput.tsx",
    "web/scripts/index-contribution-card.test.cjs",
    "test_jp_index_contribution.py",
    "test_argus_index_factor_input.py",
    "jp_index_contribution.py",
    "argus_index_factor_input.py",
    "test_argus_brief_schedule.py",
    "argus_brief_schedule.py",
    "test_argus_ai_usage_report.py",
    "scripts/ai_usage_report.py",
    ".github/workflows/ai-usage-report.yml",
    "test_argus_cost_checkpoint_interval.py",
    "test_ledger_private_mirror.py",
    "scripts/ledger_private_mirror.sh",
    ".github/workflows/ledger-private-mirror.yml",
    "test_argus_news_reading_depth.py",
    "web/scripts/today-card-order.test.mjs",
    "docs/TODAY_CARD_ORDER.md",
    "web/src/components/today/WeightedPerInput.tsx",
    "web/src/components/dashboard/EventResultBrief.tsx",
    "web/scripts/weighted-per-browser.test.mjs",
    "web/scripts/event-result-brief.test.cjs",
    "test_argus_weighted_per.py",
    "docs/operations/manual-weighted-per-and-event-results.md",
    "argus_weighted_per.py",
    "web/src/types/watch.ts",
    "test_argus_tachibana_quote_display.py",
    "web/scripts/jp-price-read-runtime.test.mjs",
    "docs/operations/jp-price-display-return.md",
    "argus_tachibana_quote_display.py",
    "test_argus_notification_brief.py",
    "argus_notification_brief.py",
    "test_argus_market_input_backup_original_reuse.py",
    "docs/argus-deep-memory-attribution.md",
    "test_jp_market_session_reaction.py",
    "test_jp_market_nfp_http_receipt.py",
    "test_jp_market_material_runtime.py",
    "test_jp_market_macro_http_receipt.py",
    "test_jp_market_analog_cache_revisions.py",
    "jp_market_session_reaction.py",
    "jp_market_material_reactions.py",
    "jp_market_macro_http_receipt.py",
    "docs/operations/material-session-reactions.md",
    "web/src/routes/ThirteenM.tsx",
    "web/src/routes/ThirteenM.css",
    "web/scripts/return-geometry.test.mjs",
    "docs/operations/13m-return-geometry.md",
    "test_brief_cost_window.py",
    "test_argus_brief_call_reduction.py",
    "scripts/brief_cost_window.py",
    "docs/operations/brief-call-reduction.md",
    "web/src/hooks/useCreditConditions.ts",
    "test_argus_jgb_archive.py",
    "test_argus_future_map_scoring.py",
    "argus_future_map_scoring.py",
    "web/src/domain/cryptoPriceDisplay.ts",
    "web/scripts/crypto-price-display.test.cjs",
    "web/src/lib/savedOverviewCache.ts",
    "web/src/lib/marketBriefCache.ts",
    "web/scripts/saved-read-cache.test.cjs",
    "web/scripts/navigation-cache-browser.test.mjs",
    "test_argus_session_overview_read.py",
    "test_argus_brief_cached_read.py",
    "web/src/domain/assetEarnings.ts",
    "web/src/components/assetDesk/AssetEarnings.tsx",
    "web/scripts/asset-earnings.test.cjs",
    "test_argus_asset_earnings.py",
    "argus_asset_earnings.py",
    "test_argus_warning_earnings_study.py",
    "test_argus_warning_earnings_company_receipts.py",
    "argus_warning_earnings_study.py",
    "web/scripts/browser-rate-limit-context.test.mjs",
    "web/scripts/browser-rate-limit-proof.test.cjs",
    "web/scripts/browser-rate-limit-proof.mjs",
    "test_argus_market_input_backup.py",
    "argus_market_input_backup.py",
    "test_argus_warning_candidates_history.py",
    "test_argus_warning_candidates_glue.py",
    "test_argus_seven_session_collection.py",
    "test_argus_warning_candidates.py",
    "argus_warning_candidates_history.py",
    "argus_warning_candidates.py",
    "web/src/lib/accountWatchlistSync.ts",
    "web/scripts/account-watchlist-sync.test.cjs",
    "test_argus_account_watchlist.py",
    "docs/operations/account-watchlist-sync.md",
    "argus_account_watchlist.py",
    "web/src/components/dashboard/InstitutionalView.tsx",
    "web/src/components/assetDesk/detailReading.ts",
    "web/src/components/assetDesk/AssetWhyPanel.tsx",
    "web/src/components/assetDesk/AssetTargetDetails.tsx",
    "web/src/components/assetDesk/AssetScenarioPanel.tsx",
    "web/scripts/asset-detail-reading.test.cjs",
    "web/src/domain/assetOutlook.ts",
    "web/src/components/assetDesk/AssetOutlookSummary.tsx",
    "web/src/components/assetDesk/AssetFlowPanel.tsx",
    "web/scripts/asset-outlook.test.cjs",
    "test_argus_asset_outlook_supply.py",
    "argus_supply_demand.py",
    "web/scripts/warning-performance.test.cjs",
    "test_argus_warning_history.py",
    "test_argus_earnings_history.py",
    "docs/WARNING_CONDITIONS_VALIDATION.md",
    "argus_warning_history.py",
    "argus_earnings_history.py",
    "argus_earnings_scope.py",
    "test_argus_earnings_scope.py",
    "test_argus_earnings_composite_storage.py",
    "web/src/lib/japanMarketComparisonReply.ts",
    "web/src/components/dashboard/MobileStickyCommand.tsx",
    "test_persist_backup_vault.py",
    "scripts/persist_backup_vault.py",
    "test_jp_market_close_refresh.py",
    "jp_market_close_refresh.py",
    "docs/operations/nikkei-close-refresh.md",
    "web/src/domain/dataShortfalls.ts",
    "web/scripts/market-brief-recovery.test.cjs",
    "web/scripts/app-resume-policy.test.mjs",
    "web/scripts/app-resume-browser.test.mjs",
    "web/scripts/app-resume-runtime.test.mjs",
    "web/src/components/today/AssetImpactCards.tsx",
    "web/src/components/today/AssetImpactCards.css",
    "web/src/components/common/AssetReadingCard.css",
    "test_tachibana_readonly_return.py",
    "scripts/tachibana_price_measure.py",
    "docs/operations/tachibana-readonly-return.md",
    "argus_providers/tachibana/usage_policy.py",
    "argus_providers/tachibana/price_runtime.py",
    "test_argus_credit_publication.py",
    "argus_credit_publication.py",
    "test_argus_collection_health.py",
    "docs/ops/recovery-phase-a-public-operational-boundary.md",
    "argus_diagnostics_contract.py",
    "argus_collection_health.py",
    "test_jpx_credit_valuation_monthly.py",
    "scripts/jpx_credit_valuation_monthly.py",
    "test_argus_credit_weekly_valuation.py",
    "test_argus_credit_valuation_d01.py",
    "test_argus_credit_valuation_ledger.py",
    "test_argus_jpx_credit_valuation.py",
    "docs/JPX_CREDIT_VALUATION_INPUTS.md",
    "argus_jpx_credit_valuation.py",
    "DEPLOY_BACKEND.md",
    "test_argus_public_feed_fetch.py",
    "argus_public_feed_fetch.py",
    "web/src/lib/watchlistAutoSync.ts",
    "web/src/hooks/useWatchlistSync.ts",
    "web/scripts/watchlist-auto-sync.test.cjs",
    "test_argus_private_membership.py",
    "argus_watchlist_sync.py",
    "argus_private_membership.py",
    "web/src/domain/sevenSignReading.ts",
    "docs/PER_CURRENT_AUTHORITY.md",
    "web/src/lib/watchlistMembershipRestore.ts",
    "web/scripts/watchlist-membership-restore.test.cjs",
    "test_intel_backend.py",
    "docs/V13_LEGACY_DATA_REPAIR_2026-10-05.md",
    "docs/V13_LEGACY_ACCEPTANCE_CURRENT.md",
    "test_smoke_execution.py",
    "docs/V13_LEGACY_RUNTIME_REPAIR_2026-10-05.md",
    "web/src/components/dashboard/EventImpactBadge.tsx",
    "web/src/lib/todayEventSchedule.ts",
    "web/src/components/dashboard/TodayEventSchedule.tsx",
    "web/scripts/today-event-schedule.test.cjs",
    "web/scripts/decision-reading-browser.test.mjs",
    "web/scripts/chart-reading-browser.test.mjs",
    "web/scripts/owner-login-failure.test.cjs",
    "web/src/lib/researchChart.ts",
    "web/src/components/chart/NikkeiResearchChart.tsx",
    "web/src/components/chart/NikkeiResearchChart.css",
    "web/scripts/research-chart.test.cjs",
    "test_jp_market_chart_layers.py",
    "jp_market_chart_layers.py",
    "web/src/lib/marketWording.ts",
    "web/scripts/owner-lock-reason.test.cjs",
    "web/scripts/future-map-refresh.test.cjs",
    "web/dev-dist/workbox-a6c00840.js",
    "docs/FUTURE_MAP_DELIVERY.md",
    "web/src/components/today/CandidateBoard.tsx",
    "web/scripts/candidate-board.test.cjs",
    "test_jp_market_candidates.py",
    "jp_market_candidates.py",
    "web/src/hooks/useFutureMap.ts",
    "web/src/components/today/FutureMapCard.tsx",
    "web/src/components/today/FutureMapCard.css",
    "web/scripts/future-map-card.test.cjs",
    "test_argus_future_map.py",
    "argus_future_map.py",
    "test_argus_brief_fact_provenance_contract.py",
    "web/src/hooks/useAnalystTargets.ts",
    "test_argus_target_price_probe.py",
    "test_argus_target_price_news.py",
    "test_argus_analyst_targets.py",
    "argus_target_price_news.py",
    "argus_analyst_targets.py",
    "ops/calendar/nikkei225_constituent_changes.json",
    "argus_level_map_backup.py",
    "web/src/lib/levelMap.ts",
    "web/src/components/today/LevelMapCard.tsx",
    "web/src/components/today/LevelMapCard.css",
    "web/scripts/level-map-card.test.cjs",
    "test_argus_macro_frequency.py",
    "argus_macro_frequency.py",
    "test_jp_market_level_map.py",
    "jp_market_level_map.py",
    # Owner-requested EPS input-gap repair contract; no formula/trade change.
    "docs/operations/eps-input-completeness.md",
    "test_argus_response_compression.py",
    "ops/calendar/us_policy_dates.json",
    "ops/calendar/jp_index_sq_2027.json",
    "test_argus_ex_dividend_glue.py",
    "test_argus_ex_dividend.py",
    "argus_ex_dividend.py",
    "ops/calendar/msci_index_review.json",
    "test_argus_mission_starvation.py",
    "test_argus_market_position_memory.py",
    "test_argus_market_position_glue.py",
    "argus_market_position_memory.py",
    "web/scripts/market-position-card.test.cjs",
    "web/src/components/today/MarketPositionCard.tsx",
    "web/src/components/today/MarketPositionCard.css",
    "test_argus_macro_release_reaction.py",
    "test_argus_macro_release_glue.py",
    "argus_macro_release_reaction.py",
    "docs/V13_8_REQUIREMENTS.md",
    "web/src/lib/positionExposureShare.ts",
    "web/src/lib/japanEquityCalendar.ts",
    "web/src/hooks/useJapanEquityCalendar.ts",
    "web/src/components/today/EquityEventList.tsx",
    "web/src/components/today/EquityEventList.css",
    "web/src/components/dashboard/TradeJournalCard.tsx",
    "web/src/components/dashboard/ProHandoffButton.tsx",
    "web/src/components/dashboard/PortfolioExposureCard.tsx",
    "web/src/components/dashboard/PortfolioDecisionOverview.tsx",
    "web/src/components/dashboard/PortfolioDecisionOverview.css",
    "web/src/components/dashboard/LearningDashboardCard.tsx",
    "web/src/components/dashboard/FireCoreCard.tsx",
    "web/src/components/dashboard/DecisionQualityCard.tsx",
    "web/scripts/recovery-durability.test.mjs",
    "web/scripts/fixtures/equity-calendar.json",
    "web/scripts/equity-calendar.test.cjs",
    "test_jp_market_sign_event_study.py",
    "jp_market_sign_event_study.py",
    "argus_investment_universe.py",
    "test_jp_equity_event_calendar.py",
    "test_jp_equity_calendar_route.py",
    "test_argus_macro_release_watch.py",
    "ops/calendar/jp_macro_2026.json",
    "jp_equity_event_calendar.py",
    "argus_macro_release_watch.py",
    "test_argus_holiday_calendar.py",
    "test_argus_today_intelligence.py",
    "test_argus_relative_strength_pit.py",
    "test_argus_market_intelligence.py",
    "test_argus_index_live_route.py",
    "test_argus_index_live.py",
    "argus_index_live.py",
    "web/src/lib/todayDecision.ts",
    "web/src/components/today/TodayDecisionStrip.tsx",
    "web/src/components/today/TodayDecisionStrip.css",
    "web/scripts/today-decision.test.cjs",
    "test_argus_forecast_track_record_route.py",
    "test_argus_asset_chart_retired.py",
    "test_jp_market_sign_conditions.py",
    "test_jp_market_analog_backtest.py",
    "jp_market_analog_backtest.py",
    "test_jp_market_loss_proxy.py",
    "test_jp_market_sq_rule.py",
    "test_jp_market_feature_history_stability.py",
    "test_argus_analog_series_glue.py",
    "docs/ops/jp-market-condition-series.md",
    "test_argus_v13_3_6.py",
    ".github/workflows/pages-deploy-watchdog.yml",
    "docs/ops/ai-execution-settings.md",
    "test_argus_chart_intelligence.py",
    "test_argus_verified_snapshot.py",
    "test_argus_index_valuation_proxy_glue.py",
    "docs/ops/index-valuation-proxy.md",
    "docs/ops/tdnet-addon-cancellation.md",
    # v13.5.54 (production measurement 2026-09-04). The verifier compares
    # methodVersion with strict equality; the frontend pin stopped at three
    # segments when scanner.py grew a fourth in v13.5.14, so every verified
    # snapshot was rejected as method_incompatible, the client cache held
    # zero records, and each release's seed-warm-profile job timed out,
    # skipping the downstream acceptance jobs. The asset-chart pin had the
    # same drift. These paths correct the two consumer pins to the producer
    # identities and pin the equality in CI (reading the real backend value)
    # so a future method change fails until the frontend is deliberately
    # updated. Verification is not weakened; no prefix matching.
    "web/src/lib/assetChartCache.ts",
    "web/scripts/verified-snapshot.test.mjs",
    "web/scripts/asset-chart-policy.test.cjs",
    "web/scripts/method-version-contract.mjs",
    "test_argus_method_version_contract.py",
    # v13.5.53 (owner 2026-09-04: 「イベントが何もないことはないはず」). The asset
    # card asserted 「直近の関連イベント・材料の紐付けはありません」 and EVENT
    # EXPOSURE 「直近紐付けなし」 whenever the important-events feed had not been
    # read, turning an unread feed into a claim about the calendar. These three
    # display paths carry the "not known" distinction. Investment and
    # calibration authority stay outside this list.
    "web/src/components/assetDesk/types.ts",
    "web/src/components/assetDesk/AssetEventsPanel.tsx",
    "web/src/components/assetDesk/AssetPositionPanel.tsx",
    "web/src/components/assetDesk/AssetEvidenceSummary.tsx",
    # v13.5.54 (owner 2026-09-04: 「日経平均などの指数がトップに表示されていない、
    # まだETF」). The Today headline draws the index the owner reasons in; the
    # verified ETF snapshot remains the decision anchor and the panel discloses
    # it. Display authority only — investment and calibration authority stay
    # outside this list.
    "web/src/domain/marketInstruments.ts",
    "test_argus_cost_policy.py",
    "test_argus_foundation_jobs.py",
    "test_argus_research_benchmark.py",
    "test_argus_v12_3_0.py",
    "web/src/types/marketLedger.ts",
    ".github/actions/v13-5-pre-mutation-rehearsal/action.yml",
    ".github/workflows/caos-scan.yml",
    ".github/workflows/deploy-pages.yml",
    ".github/workflows/market-public-acceptance.yml",
    ".github/workflows/news-intake-ops.yml",
    ".github/workflows/prediction-ledger.yml",
    ".github/workflows/market-alerts.yml",
    ".github/workflows/event-ledger.yml",
    ".github/workflows/learning-memory.yml",
    ".github/workflows/release-gate.yml",
    "argus_breadth_worker.py",
    "argus_causal_event_memory.py",
    "argus_checkpoint_v2.py",
    "argus_gmail_intake.py",
    "argus_market_shock.py",
    "argus_news_i18n.py",
    "argus_news_intelligence.py",
    "argus_route_catalog.py",
    "argus_today_headline.py",
    "backend-version.json",
    "bridge/moomoo_push.py",
    "docs/ARGUS_V13_5_4_CAUSAL_EVENT_MEMORY.md",
    "product-version.json",
    "release/v13-accepted-fix-manifest.json",
    "scanner.py",
    "scripts/checkpoint_v2_isolated_probe.py",
    "scripts/news_gmail_authorize.py",
    "scripts/normalized_hash_resource_probe.py",
    "scripts/checkpoint_v2_resource_probe.py",
    "scripts/release_gate.sh",
    "scripts/v13_5_pre_mutation_rehearsal.py",
    "scripts/v13_5_release_certificate.py",
    "scripts/v13_5_source_provenance.py",
    "scripts/workflow_http.py",
    "test_argus_deploy_scope.py",
    "test_argus_causal_event_memory.py",
    "test_argus_causal_event_memory_backend.py",
    "test_argus_bridge_v1157.py",
    "test_argus_mission_tick_durability.py",
    "test_jp_market_engine_non_regression.py",
    "test_argus_gmail_intake.py",
    "test_argus_market_shock.py",
    "test_argus_news_i18n.py",
    "test_argus_news_intelligence.py",
    "test_argus_news_pipeline.py",
    "test_argus_notification_eligibility.py",
    "test_argus_public_operational_boundary.py",
    "test_argus_release_identity.py",
    "test_argus_v12_2_12.py",
    "test_argus_v12_4_0.py",
    "test_argus_v13_1_0.py",
    "test_caos_workflow_recovery.py",
    "test_remote_journal_rearm.py",
    "test_v13_5_release_certificate.py",
    "test_v13_5_pre_mutation_rehearsal.py",
    "test_v13_5_source_provenance.py",
    "test_verify_public_candidate_release.py",
    "web/package-lock.json",
    "web/package.json",
    "web/scripts/full-release-simulation.mjs",
    "web/scripts/argus-engine.test.cjs",
    "web/scripts/asset-desk.test.cjs",
    "web/scripts/causal-event-memory.test.mjs",
    "web/scripts/iphone-profile.mjs",
    "web/scripts/market-data-truth.test.cjs",
    "web/scripts/market-system-integrity.test.cjs",
    "web/scripts/mobile-today-acceptance.mjs",
    "web/scripts/mobile-today-integrity.test.mjs",
    "web/scripts/owner-functional-ui.test.mjs",
    "web/scripts/release-state-machine.mjs",
    "web/scripts/release-state-machine.test.mjs",
    "web/scripts/release-fixture-target.mjs",
    "web/scripts/acceptance-runtime.test.mjs",
    "web/scripts/round3-product-final.test.mjs",
    "web/scripts/runtime-version-truth.test.mjs",
    "web/scripts/today-benchmark.mjs",
    "web/src/App.tsx",
    "web/index.html",
    "web/src/main.tsx",
    "web/vite.config.ts",
    "web/src/components/dashboard/MobileStickyCommand.css",
    "web/src/components/NavRail.css",
    "web/src/components/assetDesk/AssetDecisionCard.tsx",
    "web/src/components/assetDesk/AssetDecisionDetails.tsx",
    "web/src/components/assetDesk/AssetDecisionSummary.tsx",
    "web/src/components/assetDesk/AssetDesk.css",
    "web/src/components/assetDesk/AssetDeskList.tsx",
    "web/src/components/chart/ChartIntelligencePanel.css",
    "web/src/components/chart/ChartIntelligencePanel.tsx",
    "web/src/components/today/ArgusToday.css",
    "web/src/components/today/ArgusTodayPanel.tsx",
    "web/src/hooks/useAssetIntel.ts",
    # v13.5.36 (external-review conformance batch): JP_MARKET_ENGINE CORE production
    # wiring (item B), MARKET VIEW/ACTION separation display (item A), event
    # constraint tiering + uncapped imminent feed (item C), and the
    # degraded-feed kernel split (item F).
    "web/src/domain/importantEventsTier.ts",
    "web/src/domain/newsSignalGate.ts",
    "web/scripts/news-signal-gate.test.cjs",
    # v13.5.36 owner directive: internal engine names removed from every
    # user-visible surface (jargon-free UI sweep).
    "web/src/components/dashboard/DownsideIncidentCard.tsx",
    "web/src/domain/assetDecision.ts",
    "web/src/routes/CorePortfolio.tsx",
    "web/src/hooks/useImportantEvents.ts",
    "web/scripts/important-events-tier.test.cjs",
    "web/src/hooks/useChartIntelligence.ts",
    "web/src/hooks/useMarketNews.ts",
    "web/src/components/settings/NewsIntakePanel.tsx",
    "web/src/hooks/useMarketShock.ts",
    "web/src/hooks/useNewsIntelligence.ts",
    "web/src/hooks/useTodayHeadline.ts",
    "web/src/domain/assetDesk.ts",
    "web/src/domain/argusTodayView.ts",
    "web/src/lib/notifications.ts",
    "web/src/routes/Settings.tsx",
    "web/src/lib/sdaDeviceLocal.ts",
    "web/src/lib/todayHeadline.ts",
    "web/src/lib/verifiedSnapshot.ts",
    # v13.5.57: the canonical contract names the DECISION SUBJECT (verified
    # ETF), not the drawn index series. These acceptance-contract test lanes
    # pinned the old attribute expression and now pin the subject form.
    "web/scripts/market-replay.test.mjs",
    "web/scripts/public-market-acceptance.contract.test.mjs",
    "web/src/lib/verify.worker.ts",
    "web/src/lib/verifyWorkerClient.ts",
    "web/src/routes/CommandCenter.tsx",
    "web/src/routes/PageShell.tsx",
    "web/src/routes/Watchlist.tsx",
    "web/src/types/assetItem.ts",
    # v13.5.36 owner spec conformance (2026-08-22): news-risk ⊥ market
    # confirmation, tri-state Action Priority context, honest probability-truth
    # evidence, the canonical artifact resolver boundary (backend
    # decision-evidence route + device resolver + SDA registration seam),
    # canonical candidateAction in issued decisions, and the encrypted-vault
    # ride-along for the append-only device SDA ledger.
    "argus_action_priority.py",
    "argus_single_decision.py",
    "argus_today_intelligence.py",
    "test_argus_action_priority.py",
    "test_jp_market_engine_conditioning.py",
    "test_argus_decision_evidence.py",
    "test_argus_market_truth_scanner.py",
    "test_argus_v12_rc.py",
    "web/scripts/backup-protection-contract.test.cjs",
    "web/scripts/canonical-decision-evidence.test.cjs",
    "web/scripts/device-local-sda-ledger.test.cjs",
    "web/src/domain/actionPriority.ts",
    "web/src/domain/canonicalDecisionEvidence.ts",
    "web/src/domain/probabilityTruth.ts",
    "web/src/main.tsx",
    "web/src/domain/singleDecisionAuthority.ts",
    "web/src/hooks/useDecisionEvidence.ts",
    "web/src/lib/backup.ts",
    # Recovery-only merges (PR #235-#251) were admitted to protected main
    # through the independent Recovery certificate route
    # (scripts/recovery_admission.py, pinned payload digest), not through this
    # product certificate.  They are already on main; this PR authors no change
    # to any of them.  Listing them keeps the product semantic diff against the
    # accepted v13.5.0 source closed and computable for later product
    # candidates.  Recovery authority, Soak, and acceptance clock stay untouched.
    ".github/workflows/caos-watchtower.yml",
    ".github/workflows/checkpoint-v2-gate.yml",
    ".github/workflows/ci.yml",
    ".github/workflows/memory-attribution.yml",
    "argus_recovery_phase_a_adapter.py",
    "argus_remote_journal.py",
    "argus_remote_receipt_queue.py",
    "argus_remote_recovery.py",
    "argus_remote_recovery_limits.py",
    "docs/EC2_MISSION_SCHEDULER.md",
    "docs/ops/permanent-scheduler-identity-and-soak.md",
    "docs/ops/recovery-phase-a-integration.md",
    "ops/systemd/argus-remote-journal-rearm.service",
    "ops/systemd/argus-remote-journal-rearm.timer",
    "ops/systemd/argus-watchtower-writer.service",
    "ops/systemd/argus-watchtower-writer.timer",
    "scripts/argus_remote_journal_rearm.py",
    "scripts/argus_watchtower_writer_dispatch.py",
    "scripts/install_argus_mission_timer.sh",
    "scripts/install_argus_remote_journal_rearm.sh",
    "scripts/install_argus_watchtower_writer.sh",
    "scripts/prepare_remote_journal_publish.py",
    "scripts/recovery_admission.py",
    "scripts/remote_journal_publish_policy.py",
    "scripts/remote_receipt_drain.py",
    "scripts/repin_recovery_admission.py",
    "test_argus_checkpoint_v2_isolated.py",
    "test_argus_identity_installer.py",
    "test_argus_persistent_mission_storage.py",
    "test_argus_recovery_phase_a_adapter.py",
    "test_argus_v12_3_2.py",
    "test_argus_v13_4_2_remote_receipts.py",
    "test_recovery_admission.py",
    "test_remote_receipt_drain.py",
    "test_remote_recovery_nonce_bootstrap.py",
    "test_remote_recovery_publish.py",
    "test_remote_recovery_restore.py",
    "test_repin_recovery_admission.py",
    # Tachibana e-Branch v4r10 READ-ONLY SHADOW market-data provider, disabled
    # by default (candidate a6648da1, tree ec101b16).  A new isolated package
    # with no scanner import, no public route, no order/amend/cancel surface,
    # and no path to SDA authority; enable flags default to
    # ENABLED=false / SHADOW_ONLY=true / AUTHORITATIVE=false.
    "argus_providers/__init__.py",
    "argus_providers/tachibana/__init__.py",
    "argus_providers/tachibana/client.py",
    "argus_providers/tachibana/config.py",
    "argus_providers/tachibana/cross_validation.py",
    "argus_providers/tachibana/event_stream.py",
    "argus_providers/tachibana/evidence.py",
    "argus_providers/tachibana/models.py",
    "argus_providers/tachibana/normalization.py",
    "argus_providers/tachibana/redaction.py",
    "argus_providers/tachibana/runtime.py",
    "argus_providers/tachibana/sensor.py",
    "argus_providers/tachibana/session.py",
    "argus_providers/tachibana/session_truth.py",
    "argus_providers/tachibana/singleton.py",
    "docs/evidence/tachibana-v4r10-2026-09-01.md",
    "docs/operations/tachibana-live-shadow.md",
    "requirements-tachibana.txt",
    "scripts/tachibana_live_acceptance.py",
    "scripts/tachibana_live_sensor_service.py",
    "scripts/tachibana_readonly_smoke.py",
    "test_argus_tachibana_sensor.py",
    # v13.5.38 Tachibana LIVE product integration: the single product-owned
    # adapter boundary (argus_tachibana_live), the owner-facing MARKET SIGNALS
    # SIG-01..07 projection (argus_market_signals, embedded in the JP_MARKET_ENGINE market
    # view), and the Today surfaces that render them.  No scanner/route
    # change is authored here (those stay under the Recovery admission pin).
    "argus_market_signals.py",
    "argus_tachibana_live.py",
    "test_argus_market_signals.py",
    "test_argus_tachibana_live.py",
    "web/src/domain/marketSignals.ts",
    "web/src/domain/tachibanaLive.ts",
    "web/src/components/assetDesk/deskFormat.ts",
    "web/src/hooks/useSystemHealth.ts",
    "web/src/lib/assetStrategy.ts",
    "argus_chart_bootstrap.py",
    "argus_japan_valuation.py",
    "argus_important_events.py",
    "test_important_events.py",
    "test_argus_dashboard_event_summary.py",
    "web/src/lib/dashboardEventState.ts",
    "web/src/hooks/useDashboardEvents.ts",
    "web/src/domain/eventTitleJa.ts",
    "web/src/components/dashboard/ImportantEventsCard.tsx",
    "web/src/components/dashboard/ImportantEventsCard.css",
    "web/scripts/live-intelligence-cache.test.cjs",
    "web/scripts/event-title-ja.test.cjs",
    "test_argus_japan_valuation.py",
    "test_jp_market_engine.py",
    "web/src/hooks/useJapanWatchlist.ts",
    "web/src/domain/jpWatchFallback.ts",
    "web/scripts/jp-watch-fallback.test.cjs",
    "test_argus_chart_bootstrap.py",
    "argus_dashboard_event_summary.py",
    "argus_macro_event_analysis.py",
    "test_argus_important_events_product_correctness.py",
    "argus_news_freshness.py",
    "argus_mover_cause.py",
    "argus_chart_intelligence.py",
    "argus_decision_evidence_bundle.py",
    "argus_scheduler.py",
    "argus_verified_snapshot.py",
    "argus_risk_discipline.py",
    "argus_research.py",
    "argus_fastdate.py",
    "test_argus_fastdate.py",
    "test_argus_dashboard_events_backend.py",
    "test_argus_macro_v115_backend.py",
    "web/scripts/frontend-market-event-truth.test.cjs",
    "web/scripts/market-signals.test.cjs",
    "web/scripts/tachibana-live.test.cjs",
    "docs/operations/tachibana-live-shadow.md",
})


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode()


def sha256_hex(value: Any) -> str:
    raw = value if isinstance(value, bytes) else canonical_bytes(value)
    return hashlib.sha256(raw).hexdigest()


def _is_sha(value: Any) -> bool:
    return type(value) is str and len(value) == 40 \
        and all(character in "0123456789abcdef" for character in value)


def _load(path: pathlib.Path) -> Dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"source_provenance_json_invalid:{path}") from exc
    if type(value) is not dict:
        raise ValueError(f"source_provenance_json_object_required:{path}")
    return value


def _write(path: pathlib.Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(
        value, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8")


def _git(repo: pathlib.Path, *args: str, check: bool = True) -> str:
    result = subprocess.run(
        ["git", *args], cwd=repo, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=False)
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().replace("\n", " ")
        raise ValueError(f"git_{args[0].replace('-', '_')}_failed:{detail[:300]}")
    return result.stdout.strip() if result.returncode == 0 else ""


def _resolve(repo: pathlib.Path, ref: str, kind: str) -> str:
    if kind not in {"commit", "tree"}:
        raise ValueError("source_provenance_internal_kind")
    value = _git(repo, "rev-parse", "--verify", f"{ref}^{{{kind}}}")
    if not _is_sha(value):
        raise ValueError(f"{kind}_identity_invalid")
    return value


def _sanitize_remote(url: str) -> str:
    if url.startswith("git@github.com:"):
        return "https://github.com/" + url.split(":", 1)[1]
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme in {"http", "https"}:
        host = parsed.hostname or ""
        port = f":{parsed.port}" if parsed.port else ""
        return urllib.parse.urlunsplit(
            (parsed.scheme, host + port, parsed.path, "", ""))
    return url


def _validate_remote(url: str, *, allow_local_remote: bool) -> str:
    clean = _sanitize_remote(url)
    normalized = clean[:-1] if clean.endswith("/") else clean
    canonical = CANONICAL_REMOTE[:-4] if CANONICAL_REMOTE.endswith(".git") \
        else CANONICAL_REMOTE
    candidate = normalized[:-4] if normalized.endswith(".git") else normalized
    if not allow_local_remote and candidate != canonical:
        raise ValueError(f"accepted_source_remote_mismatch:{clean}")
    return clean


def _certificate_identity(path: pathlib.Path) -> Dict[str, Any]:
    value = _load(path)
    digest = value.get("certificateDigest")
    body = dict(value)
    body.pop("certificateDigest", None)
    if type(digest) is not str or len(digest) != 64 \
            or digest != sha256_hex(body):
        raise ValueError("source_provenance_certificate_digest_invalid")
    return value


def _manifest_identity(repo: pathlib.Path) -> Dict[str, Any]:
    manifest = _load(repo / "release/v13-accepted-fix-manifest.json")
    source = manifest.get("canonicalSource")
    if type(source) is not dict or source.get("head") != ACCEPTED_V13_SOURCE \
            or source.get("tree") != ACCEPTED_V13_TREE:
        raise ValueError("accepted_source_authority_conflict")
    return manifest


def validate_product_semantic_diff(
        candidate_ref: str, *, repo: pathlib.Path = ROOT) -> Dict[str, Any]:
    accepted_commit = _resolve(repo, ACCEPTED_V13_SOURCE, "commit")
    accepted_tree = _resolve(repo, accepted_commit, "tree")
    if accepted_commit != ACCEPTED_V13_SOURCE:
        raise ValueError("accepted_v13_source_commit_mismatch")
    if accepted_tree != ACCEPTED_V13_TREE:
        raise ValueError("accepted_v13_source_tree_mismatch")
    candidate_commit = _resolve(repo, candidate_ref, "commit")
    changed = _git(repo, "diff", "--name-only", accepted_commit,
                   candidate_commit).splitlines()
    if len(changed) != len(set(changed)):
        raise ValueError("product_semantic_diff_duplicate_path")
    unauthorized = sorted(set(changed) - AUTHORIZED_EXTENSION_PATHS)
    reviewed = []
    for path in unauthorized:
        expected = REVIEWED_EXTENSION_BLOBS.get(path)
        if expected and _git(repo, "rev-parse", "--verify",
                             f"{candidate_commit}:{path}", check=False) == expected:
            reviewed.append({"path": path, "blobSha": expected})
    unauthorized = sorted(set(unauthorized) - {item["path"] for item in reviewed})
    replaced, removed_paths = [], set()
    for path in unauthorized:
        if _git(repo, "cat-file", "-t", f"{candidate_commit}:{path}", check=False):
            continue
        old_blob = _git(repo, "rev-parse", "--verify", f"{accepted_commit}:{path}", check=False)
        target = HISTORICAL_REPLACED_BLOBS.get(old_blob)
        if (not target or target not in AUTHORIZED_EXTENSION_PATHS
                or target not in changed
                or _git(repo, "cat-file", "-t", f"{candidate_commit}:{target}", check=False) != "blob"):
            continue
        if any(item["acceptedBlobSha"] == old_blob for item in replaced):
            raise ValueError("historical_replacement_ambiguous")
        replaced.append({"acceptedBlobSha": old_blob, "replacementPath": target})
        removed_paths.add(path)
    unauthorized = sorted(set(unauthorized) - removed_paths)
    if unauthorized:
        path_ids = [hashlib.sha256(path.encode("utf-8")).hexdigest()[:16]
                    for path in unauthorized]
        raise ValueError(
            "product_semantic_change_required:path_ids=" + ",".join(path_ids))
    result = {
        "status": "PASS",
        "acceptedSource": accepted_commit,
        "acceptedTree": accepted_tree,
        "changedPaths": sorted(set(changed) - removed_paths),
        "productSemanticChange": False,
    }
    if reviewed:
        result["reviewedExtensionBlobs"] = reviewed
    if replaced:
        result["removedHistoricalBlobs"] = sorted(replaced, key=lambda item: item["acceptedBlobSha"])
    return result


def acquire_source(
        *, repo: pathlib.Path, remote: str, accepted_source: str,
        accepted_tree: str, candidate_sha: str, candidate_tree: str,
        certificate_path: pathlib.Path, release_merge_sha: Optional[str] = None,
        release_merge_tree: Optional[str] = None,
        allow_local_remote: bool = False) -> Dict[str, Any]:
    repo = repo.resolve()
    if accepted_source != ACCEPTED_V13_SOURCE \
            or accepted_tree != ACCEPTED_V13_TREE:
        raise ValueError("accepted_source_authority_conflict")
    if not _is_sha(candidate_sha) or not _is_sha(candidate_tree):
        raise ValueError("candidate_identity_invalid")
    if (release_merge_sha is None) != (release_merge_tree is None):
        raise ValueError("release_merge_identity_incomplete")
    if release_merge_sha is not None \
            and (not _is_sha(release_merge_sha)
                 or not _is_sha(release_merge_tree)):
        raise ValueError("release_merge_identity_invalid")

    _manifest_identity(repo)
    product = _load(repo / "product-version.json")
    if product != {"schemaVersion": "argus-product-version-v1",
                   "productVersion": PRODUCT_VERSION}:
        raise ValueError("product_version_not_v13_5")
    certificate = _certificate_identity(certificate_path)
    if certificate.get("candidate") != {
            "commitSha": candidate_sha, "treeSha": candidate_tree}:
        raise ValueError("source_provenance_certificate_candidate_mismatch")
    if certificate.get("acceptedV13Source") != {
            "commitSha": accepted_source, "treeSha": accepted_tree}:
        raise ValueError("source_provenance_certificate_source_mismatch")
    if certificate.get("productVersion") != PRODUCT_VERSION:
        raise ValueError("source_provenance_certificate_product_mismatch")

    remote_url = _validate_remote(
        _git(repo, "remote", "get-url", remote),
        allow_local_remote=allow_local_remote)
    shallow_before = _git(repo, "rev-parse", "--is-shallow-repository") == "true"
    present_before = bool(_git(
        repo, "rev-parse", "--verify", f"{accepted_source}^{{commit}}",
        check=False))

    fetch = subprocess.run([
        "git", "fetch", "--force", "--no-tags", "--no-recurse-submodules",
        "--depth=1", remote, accepted_source,
    ], cwd=repo, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
       check=False)
    if fetch.returncode != 0:
        detail = (fetch.stderr or fetch.stdout).strip().replace("\n", " ")
        raise ValueError(f"accepted_source_fetch_failed:{detail[:300]}")
    fetched_commit = _resolve(repo, "FETCH_HEAD", "commit")
    if fetched_commit != accepted_source:
        raise ValueError("accepted_source_fetch_head_mismatch")
    resolved_commit = _resolve(repo, accepted_source, "commit")
    if resolved_commit != accepted_source:
        raise ValueError("accepted_source_commit_mismatch")
    resolved_tree = _resolve(repo, resolved_commit, "tree")
    if resolved_tree != accepted_tree:
        raise ValueError("accepted_source_tree_mismatch")

    resolved_candidate = _resolve(repo, candidate_sha, "commit")
    resolved_candidate_tree = _resolve(repo, resolved_candidate, "tree")
    if resolved_candidate != candidate_sha:
        raise ValueError("candidate_commit_mismatch")
    if resolved_candidate_tree != candidate_tree:
        raise ValueError("candidate_tree_mismatch")

    release: Optional[Dict[str, Any]] = None
    if release_merge_sha is not None:
        resolved_release = _resolve(repo, release_merge_sha, "commit")
        resolved_release_tree = _resolve(repo, resolved_release, "tree")
        if resolved_release != release_merge_sha:
            raise ValueError("release_merge_commit_mismatch")
        if resolved_release_tree != release_merge_tree:
            raise ValueError("release_merge_tree_mismatch")
        if resolved_release_tree != candidate_tree:
            raise ValueError("release_merge_candidate_tree_mismatch")
        parents = _git(
            repo, "rev-list", "--parents", "-n", "1", resolved_release).split()
        if len(parents) != 3 or parents[0] != resolved_release \
                or parents[2] != candidate_sha:
            raise ValueError("release_merge_candidate_parent_mismatch")
        release = {"commitSha": resolved_release,
                   "treeSha": resolved_release_tree,
                   "candidateParentSha": parents[2]}

    semantic = validate_product_semantic_diff(candidate_sha, repo=repo)
    manifest = _manifest_identity(repo)
    body: Dict[str, Any] = {
        "schemaVersion": SCHEMA,
        "status": "PASS",
        "remote": {"name": remote, "url": remote_url},
        "fetch": {
            "requestedCommitSha": accepted_source,
            "fetchHeadCommitSha": fetched_commit,
            "depth": 1,
            "noTags": True,
            "sourcePresentBeforeFetch": present_before,
            "initialCheckoutShallow": shallow_before,
            "postFetchShallow": _git(
                repo, "rev-parse", "--is-shallow-repository") == "true",
        },
        "acceptedSource": {"commitSha": resolved_commit,
                           "treeSha": resolved_tree},
        "candidate": {"commitSha": resolved_candidate,
                      "treeSha": resolved_candidate_tree},
        "releaseMerge": release,
        "productVersion": PRODUCT_VERSION,
        "certificateDigest": certificate["certificateDigest"],
        "acceptedFixManifestDigest": sha256_hex(manifest),
        "semanticDiff": semantic,
    }
    body["provenanceDigest"] = sha256_hex(body)
    return body


def validate_receipt(
        value: Mapping[str, Any], *, candidate_sha: str, candidate_tree: str,
        certificate_digest: str, release_merge_sha: Optional[str] = None,
        release_merge_tree: Optional[str] = None,
        repo: pathlib.Path = ROOT) -> Dict[str, Any]:
    if type(value) is not dict:
        raise ValueError("source_provenance_receipt_object_required")
    receipt = dict(value)
    digest = receipt.pop("provenanceDigest", None)
    expected_keys = {
        "schemaVersion", "status", "remote", "fetch", "acceptedSource",
        "candidate", "releaseMerge", "productVersion", "certificateDigest",
        "acceptedFixManifestDigest", "semanticDiff",
    }
    if set(receipt) != expected_keys or type(digest) is not str \
            or len(digest) != 64 or digest != sha256_hex(receipt) \
            or receipt.get("schemaVersion") != SCHEMA \
            or receipt.get("status") != "PASS" \
            or receipt.get("acceptedSource") != {
                "commitSha": ACCEPTED_V13_SOURCE,
                "treeSha": ACCEPTED_V13_TREE} \
            or receipt.get("candidate") != {
                "commitSha": candidate_sha, "treeSha": candidate_tree} \
            or receipt.get("productVersion") != PRODUCT_VERSION \
            or receipt.get("certificateDigest") != certificate_digest:
        raise ValueError("source_provenance_receipt_invalid")
    fetch = receipt.get("fetch")
    remote = receipt.get("remote")
    if type(fetch) is not dict or set(fetch) != {
            "requestedCommitSha", "fetchHeadCommitSha", "depth", "noTags",
            "sourcePresentBeforeFetch", "initialCheckoutShallow",
            "postFetchShallow"} \
            or fetch.get("requestedCommitSha") != ACCEPTED_V13_SOURCE \
            or fetch.get("fetchHeadCommitSha") != ACCEPTED_V13_SOURCE \
            or fetch.get("depth") != 1 or fetch.get("noTags") is not True \
            or type(fetch.get("sourcePresentBeforeFetch")) is not bool \
            or type(fetch.get("initialCheckoutShallow")) is not bool \
            or type(fetch.get("postFetchShallow")) is not bool \
            or type(remote) is not dict or set(remote) != {"name", "url"} \
            or remote.get("name") != "origin" \
            or _validate_remote(remote.get("url", ""), allow_local_remote=False) \
            != remote.get("url"):
        raise ValueError("source_provenance_fetch_receipt_invalid")
    expected_release = None
    if release_merge_sha is not None or release_merge_tree is not None:
        if release_merge_sha is None or release_merge_tree is None:
            raise ValueError("release_merge_identity_incomplete")
        expected_release = {"commitSha": release_merge_sha,
                            "treeSha": release_merge_tree,
                            "candidateParentSha": candidate_sha}
    if receipt.get("releaseMerge") != expected_release:
        raise ValueError("source_provenance_release_merge_mismatch")
    semantic = validate_product_semantic_diff(candidate_sha, repo=repo)
    if receipt.get("semanticDiff") != semantic:
        raise ValueError("source_provenance_semantic_diff_mismatch")
    if receipt.get("acceptedFixManifestDigest") != sha256_hex(
            _manifest_identity(repo)):
        raise ValueError("source_provenance_manifest_mismatch")
    receipt["provenanceDigest"] = digest
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", default=str(ROOT))
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--accepted-source", required=True)
    parser.add_argument("--accepted-tree", required=True)
    parser.add_argument("--candidate-sha", required=True)
    parser.add_argument("--candidate-tree", required=True)
    parser.add_argument("--release-merge-sha", default="")
    parser.add_argument("--release-merge-tree", default="")
    parser.add_argument("--certificate", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    receipt = acquire_source(
        repo=pathlib.Path(args.repo_root), remote=args.remote,
        accepted_source=args.accepted_source, accepted_tree=args.accepted_tree,
        candidate_sha=args.candidate_sha, candidate_tree=args.candidate_tree,
        certificate_path=pathlib.Path(args.certificate),
        release_merge_sha=args.release_merge_sha or None,
        release_merge_tree=args.release_merge_tree or None)
    _write(pathlib.Path(args.out), receipt)
    print("V13_5_ACCEPTED_SOURCE_PROVENANCE=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
