(ns balance-algorithm.core-test
  (:require [clojure.test :refer [deftest is testing]]
            [balance-algorithm.core :as core]
            [balance-algorithm.dependencies :as dependencies]))

(deftest calculate-risk-test
  (testing "Dependency and change size scores contribute equally"
    (doseq [[inputs expected] [[[80 50] 65.0]
                               [[0 0] 0.0]
                               [[100 100] 100.0]
                               [[100 0] 50.0]
                               [[0 100] 50.0]]]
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
  (testing "An isolated function still has a check"
    (is (= ["Verify the behavior of shop.gd::calculate_discount."]
           (core/suggest-tests "shop.gd::calculate_discount"))))
  (testing "Callers follow the changed function in BFS order without duplicates"
    (is (= ["Verify the behavior of shop.gd::calculate_discount."
            "Verify behavior through shop.gd::update_total."
            "Verify behavior through shop.gd::checkout."]
           (core/suggest-tests "shop.gd::calculate_discount"
                               ["shop.gd::update_total" "shop.gd::checkout"
                                "shop.gd::update_total" "shop.gd::calculate_discount"])))))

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
  (testing "Reports are ordered by risk, with each function's own change size"
    (with-redefs [dependencies/analyze-project
                  (constantly {:graph {"enemy.gd::alpha" #{"enemy.gd::zeta"}
                                       "enemy.gd::zeta" #{}}
                               :files 1
                               :change-stats {"enemy.gd::alpha"
                                              {:added 1 :deleted 1 :old-lines 4 :new-lines 4}
                                              "enemy.gd::zeta"
                                              {:added 1 :deleted 1 :old-lines 1 :new-lines 1}}})]
      (let [output (with-out-str (core/-main "--diff" "examples/godot"))]
        (is (= ["enemy.gd::zeta" "enemy.gd::alpha"]
               (map second (re-seq #"Changed function: (\S+)" output))))
        (is (re-find #"Risk score: 100[.,]00" output))
        (is (re-find #"Risk score: 12[.,]50" output))
        (is (.contains output (str "Suggested checks:\n"
                                  "- Verify the behavior of enemy.gd::zeta.\n"
                                  "- Verify behavior through enemy.gd::alpha.")))))))

(deftest main-arguments-test
  (doseq [args [[] ["examples/godot"] ["--diff"]
                ["--diff" "examples/godot" "70"]
                ["examples/godot" "enemy.gd::move_enemy" "70" "50"]]]
    (is (thrown-with-msg? clojure.lang.ExceptionInfo #"Usage: lein run --diff"
                          (apply core/-main args)))))
