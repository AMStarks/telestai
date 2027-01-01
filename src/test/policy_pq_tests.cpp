// Copyright (c) 2027 The Telestai Core developers
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

#include <consensus/amount.h>
#include <policy/feerate.h>
#include <policy/policy.h>
#include <primitives/transaction.h>
#include <script/interpreter.h>
#include <script/script.h>
#include <script/solver.h>

#include <boost/test/unit_test.hpp>

#include <string>
#include <vector>

BOOST_AUTO_TEST_SUITE(policy_pq_tests)

static CScript MakeWitnessV2Script()
{
    std::vector<unsigned char> program(32, 0x11);
    return CScript() << OP_2 << program;
}

BOOST_AUTO_TEST_CASE(witness_v2_output_nonstandard_before_activation)
{
    TxoutType which_type;
    const CScript spk = MakeWitnessV2Script();
    std::vector<std::vector<unsigned char>> solutions;
    BOOST_CHECK(Solver(spk, solutions) == TxoutType::WITNESS_V2_MLDSA44);
    BOOST_CHECK(!IsStandard(spk, which_type, /*permit_pq_hybrid=*/false));
    BOOST_CHECK(which_type == TxoutType::WITNESS_V2_MLDSA44);
    BOOST_CHECK(IsStandard(spk, which_type, /*permit_pq_hybrid=*/true));
}

BOOST_AUTO_TEST_CASE(witness_v2_tx_nonstandard_reason)
{
    CMutableTransaction mtx;
    mtx.version = 2;
    mtx.vin.resize(1);
    mtx.vin[0].scriptSig = CScript() << OP_0;
    mtx.vout.resize(1);
    mtx.vout[0].nValue = 1 * COIN;
    mtx.vout[0].scriptPubKey = MakeWitnessV2Script();

    std::string reason;
    BOOST_CHECK(!IsStandardTx(CTransaction(mtx), /*max_datacarrier_bytes=*/std::nullopt,
                              /*permit_bare_multisig=*/true, CFeeRate{DUST_RELAY_TX_FEE}, reason,
                              /*permit_pq_hybrid=*/false));
    BOOST_CHECK_EQUAL(reason, "pq-hybrid-not-active");

    BOOST_CHECK(IsStandardTx(CTransaction(mtx), /*max_datacarrier_bytes=*/std::nullopt,
                             /*permit_bare_multisig=*/true, CFeeRate{DUST_RELAY_TX_FEE}, reason,
                             /*permit_pq_hybrid=*/true));
}

BOOST_AUTO_TEST_CASE(standard_flags_omit_pq_hybrid)
{
    BOOST_CHECK_EQUAL(STANDARD_SCRIPT_VERIFY_FLAGS & SCRIPT_VERIFY_PQ_HYBRID, 0u);
    BOOST_CHECK(STANDARD_SCRIPT_VERIFY_FLAGS & SCRIPT_VERIFY_DISCOURAGE_UPGRADABLE_WITNESS_PROGRAM);
}

BOOST_AUTO_TEST_CASE(witness_v2_change_output_nonstandard_before_activation)
{
    // Change outputs use the same IsStandard gate as payment outputs: a wallet
    // that emitted witness-v2 change pre-activation would create stealable coins.
    CMutableTransaction mtx;
    mtx.version = 2;
    mtx.vin.resize(1);
    mtx.vin[0].scriptSig = CScript() << OP_0;
    mtx.vout.resize(2);
    mtx.vout[0].nValue = 1 * COIN;
    mtx.vout[0].scriptPubKey = CScript() << OP_DUP << OP_HASH160 << std::vector<unsigned char>(20, 0x01) << OP_EQUALVERIFY << OP_CHECKSIG;
    mtx.vout[1].nValue = 50 * COIN; // change
    mtx.vout[1].scriptPubKey = MakeWitnessV2Script();

    std::string reason;
    BOOST_CHECK(!IsStandardTx(CTransaction(mtx), /*max_datacarrier_bytes=*/std::nullopt,
                              /*permit_bare_multisig=*/true, CFeeRate{DUST_RELAY_TX_FEE}, reason,
                              /*permit_pq_hybrid=*/false));
    BOOST_CHECK_EQUAL(reason, "pq-hybrid-not-active");
}

BOOST_AUTO_TEST_SUITE_END()
