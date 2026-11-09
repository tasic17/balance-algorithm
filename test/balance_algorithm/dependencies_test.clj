(ns balance-algorithm.dependencies-test
  (:require [clojure.test :refer [deftest is testing]]
            [balance-algorithm.dependencies :as dependencies]
            [balance-algorithm.core :as core]))

(deftest reverse-graph-test
  (is (= {"A" #{} "B" #{"A"} "C" #{"A" "B"}}
         (dependencies/reverse-graph
          {"A" #{"B" "C"} "B" #{"C"} "C" #{}}))))

(deftest affected-functions-test
  (testing "Direct and indirect callers are found in breadth-first order"
    (is (= ["B" "C" "A"]
           (dependencies/affected-functions
            {"A" #{"B"} "B" #{"D"} "C" #{"D"} "D" #{}}
            "D"))))
  (testing "Shared callers are counted once"
    (is (= ["B" "C" "A"]
           (dependencies/affected-functions
            {"A" #{"B" "C"} "B" #{"D"} "C" #{"D"} "D" #{}}
            "D"))))
  (testing "Cycles terminate and exclude the changed function"
    (is (= ["B"]
           (dependencies/affected-functions {"A" #{"B"} "B" #{"A"}} "A"))))
  (testing "Self-calls do not count as affected functions"
    (is (= [] (dependencies/affected-functions {"A" #{"A"}} "A"))))
  (testing "Callees and disconnected functions are not affected callers"
    (is (= [] (dependencies/affected-functions
               {"A" #{"B"} "B" #{} "C" #{}} "A"))))
  (testing "Missing functions are rejected"
    (is (thrown? clojure.lang.ExceptionInfo
                 (dependencies/affected-functions {"A" #{}} "missing")))))

(deftest validate-graph-test
  (doseq [graph [nil [] {"A" ["B"]} {"" #{}} {"A" #{"missing"}}
                {1 #{}} {"A" #{1}}]]
    (is (thrown? clojure.lang.ExceptionInfo
                 (dependencies/validate-graph graph))))
  (is (= {} (dependencies/validate-graph {}))))

(deftest dependency-score-test
  (is (== 0 (dependencies/dependency-score {"A" #{}} [])))
  (is (== 0 (dependencies/dependency-score {"A" #{} "B" #{}} [])))
  (is (== 50 (dependencies/dependency-score
              {"A" #{"B"} "B" #{} "C" #{}} ["A"])))
  (is (== 100 (dependencies/dependency-score
               {"A" #{"B"} "B" #{"C"} "C" #{}} ["B" "A"]))))

(deftest parser-to-bfs-test
  (let [{:keys [graph unresolved files]} (dependencies/analyze-project "examples/godot")]
    (is (= 8 (count graph)))
    (is (= #{"enemy.gd::check_collision" "enemy.gd::calculate_speed"}
           (get graph "enemy.gd::move_enemy")))
    (is (= 1 files))
    (is (empty? unresolved))
    (is (= ["enemy.gd::move_enemy" "enemy.gd::update_game"]
           (dependencies/affected-functions graph "enemy.gd::check_collision")))))

(deftest godot-command-test
  (let [output (with-out-str
                 (core/-main "examples/godot"
                             "enemy.gd::check_collision" "70" "50"))]
    (is (.contains output "Parsed GDScript files: 1"))
    (is (.contains output "Unresolved calls or scopes: 0"))
    (is (.contains output "Affected function count: 2"))
    (is (.contains output "Risk level: Medium"))
    (is (.contains output "- enemy.gd::move_enemy\n- enemy.gd::update_game"))))

(deftest missing-project-test
  (is (thrown-with-msg? clojure.lang.ExceptionInfo #"directory does not exist"
                        (dependencies/analyze-project "examples/nonexistent-godot-project"))))

(deftest unresolved-call-report-test
  (let [{:keys [graph unresolved]} (dependencies/analyze-project "test/fixtures/godot")
        output (with-out-str
                 (core/-main "test/fixtures/godot"
                             "external.gd::check_collision" "70" "50"))]
    (is (= {"external.gd::run" #{"external.gd::check_collision"}
            "external.gd::check_collision" #{}}
           graph))
    (is (= [{:caller "external.gd::run" :target "player.hit" :line 2
             :reason "Call target is not resolved to a method in the same class."}]
           unresolved))
    (is (.contains output "Unresolved calls or scopes: 1"))
    (is (.contains output "external.gd::run line 2 -> player.hit"))))

(deftest invalid-godot-arguments-test
  (is (thrown? clojure.lang.ExceptionInfo
               (core/-main "examples/godot" "enemy.gd::move_enemy" "70")))
  (is (thrown? clojure.lang.ExceptionInfo
               (core/-main "examples/godot" "enemy.gd::move_enemy" "70" "50" "extra"))))
