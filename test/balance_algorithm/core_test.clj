(ns balance-algorithm.core-test
  (:require [clojure.test :refer [deftest is testing]]
            [balance-algorithm.core :as core]))

(deftest calculate-risk-test
  (testing "Risk uses the defined weights"
    (doseq [[inputs expected] [[[80 70 50] 70.0]
                             [[0 0 0] 0.0]
                             [[100 100 100] 100.0]
                             [[100 0 0] 40.0]
                             [[0 100 0] 40.0]
                             [[0 0 100] 20.0]]]
      (is (== expected (apply core/calculate-risk inputs))
          (str "Inputs: " inputs)))))

(deftest risk-level-test
  (testing "Risk categories include the correct boundaries"
    (doseq [[risk expected] [[0 "Low"]
                            [29.9 "Low"]
                            [30 "Medium"]
                            [59.9 "Medium"]
                            [60 "High"]
                            [100 "High"]]]
      (is (= expected (core/risk-level risk))
          (str "Risk: " risk)))))

(deftest suggest-tests-test
  (testing "Known functions receive the appropriate test suggestions"
    (is (= ["Check enemy speed"
            "Check collisions with walls"
            "Check movement around obstacles"]
           (core/suggest-tests "move_enemy")))
    (is (= ["Check enemy attacks"
            "Check player health reduction"]
           (core/suggest-tests "attack_player")))
    (is (= ["Check enemy spawning"
            "Check wave completion"]
           (core/suggest-tests "spawn_wave"))))
  (testing "Unknown functions receive a manual testing suggestion"
    (is (= ["Manually test the changed function"]
           (core/suggest-tests "unknown_function")))))

(deftest risk-recommendation-test
  (testing "Recommendations match the risk category boundaries"
    (doseq [[risk expected] [[0 "Basic testing is sufficient."]
                            [29.9 "Basic testing is sufficient."]
                            [30 "Additional testing is recommended."]
                            [59.9 "Additional testing is recommended."]
                            [60 "Thorough testing is required!"]
                            [100 "Thorough testing is required!"]]]
      (is (= expected (core/risk-recommendation risk))
          (str "Risk: " risk)))))

(deftest main-output-test
  (testing "The example produces a consistent risk report"
    (is (= (str "\n=== GAMECHANGE RADAR ===\n"
                "Changed function: move_enemy\n"
                "Risk score: 70.0\n"
                "Risk level: High\n"
                "\nSuggested tests:\n"
                "- Check enemy speed\n"
                "- Check collisions with walls\n"
                "- Check movement around obstacles\n"
                "\nRecommendation:\n"
                "Thorough testing is required!\n")
           (with-out-str (core/-main))))))
