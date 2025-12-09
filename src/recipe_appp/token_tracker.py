import time
import json
from datetime import datetime
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field

@dataclass
class TokenUsage:
    phase: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    duration: float
    timestamp: str
    data_size_chars: int

@dataclass 
class RecipeTokenReport:
    recipe_id: str
    start_time: str
    end_time: str
    total_duration: float
    phases: List[TokenUsage] = field(default_factory=list)
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_gpt4o: float = 0.0
    estimated_cost_gpt4o_mini: float = 0.0
    estimated_cost_gpt35: float = 0.0

class TokenTracker:
    def __init__(self):
        self.current_recipe = None
        self.phase_start_time = None
        self.recipe_start_time = None
        
        # OpenAI pricing (per 1K tokens)
        self.pricing = {
            'gpt-4o': {'input': 0.0025, 'output': 0.010},
            'gpt-4o-mini': {'input': 0.000150, 'output': 0.000600}, 
            'gpt-3.5-turbo': {'input': 0.0005, 'output': 0.0015}
        }
    
    def estimate_tokens(self, data: Any) -> int:
        """Estimate token count (1 token ≈ 4 characters for English)"""
        return len(str(data)) // 4
    
    def start_recipe(self, recipe_inputs: Dict) -> str:
        """Start tracking a new recipe generation"""
        recipe_id = f"recipe_{int(time.time())}"
        self.recipe_start_time = time.time()
        
        self.current_recipe = RecipeTokenReport(
            recipe_id=recipe_id,
            start_time=datetime.now().strftime("%H:%M:%S"),
            end_time="",
            total_duration=0.0
        )
        
        # Log initial input
        input_tokens = self.estimate_tokens(recipe_inputs)
        self.log_phase("INITIAL_INPUT", recipe_inputs, None, input_tokens, 0)
        
        print(f"\n{'='*60}")
        print(f"🚀 RECIPE GENERATION STARTED: {recipe_id}")
        print(f"📊 Initial input tokens: {input_tokens:,}")
        print(f"⏰ Start time: {self.current_recipe.start_time}")
        print(f"{'='*60}")
        
        return recipe_id
    
    def start_phase(self, phase_name: str) -> float:
        """Start timing a specific phase"""
        self.phase_start_time = time.time()
        print(f"\n🔄 Starting phase: {phase_name}")
        return self.phase_start_time
    
    def log_phase(self, phase: str, input_data: Any, output_data: Any, 
                  input_tokens: int = None, output_tokens: int = None) -> None:
        """Log a completed phase"""
        current_time = time.time()
        duration = current_time - (self.phase_start_time or current_time)
        
        # Estimate tokens if not provided
        if input_tokens is None:
            input_tokens = self.estimate_tokens(input_data)
        if output_tokens is None and output_data:
            output_tokens = self.estimate_tokens(output_data)
        elif output_tokens is None:
            output_tokens = 0
            
        total_tokens = input_tokens + output_tokens
        
        usage = TokenUsage(
            phase=phase,
            input_tokens=input_tokens,
            output_tokens=output_tokens, 
            total_tokens=total_tokens,
            duration=duration,
            timestamp=datetime.now().strftime("%H:%M:%S"),
            data_size_chars=len(str(input_data)) + len(str(output_data or ''))
        )
        
        if self.current_recipe:
            self.current_recipe.phases.append(usage)
            self.current_recipe.total_input_tokens += input_tokens
            self.current_recipe.total_output_tokens += output_tokens
            self.current_recipe.total_tokens += total_tokens
        
        # Print phase summary
        print(f"✅ {phase} completed:")
        print(f"   Duration: {duration:.2f}s")
        print(f"   Input tokens: {input_tokens:,}")
        print(f"   Output tokens: {output_tokens:,}")
        print(f"   Total tokens: {total_tokens:,}")
        print(f"   Data size: {len(str(input_data)) + len(str(output_data or '')):,} chars")
    
    def end_recipe(self) -> RecipeTokenReport:
        """Complete recipe tracking and generate report"""
        if not self.current_recipe:
            return None
            
        self.current_recipe.end_time = datetime.now().strftime("%H:%M:%S")
        self.current_recipe.total_duration = time.time() - self.recipe_start_time
        
        # Calculate estimated costs
        total_input = self.current_recipe.total_input_tokens
        total_output = self.current_recipe.total_output_tokens
        
        for model, prices in self.pricing.items():
            input_cost = (total_input / 1000) * prices['input'] 
            output_cost = (total_output / 1000) * prices['output']
            total_cost = input_cost + output_cost
            
            if model == 'gpt-4o':
                self.current_recipe.estimated_cost_gpt4o = total_cost
            elif model == 'gpt-4o-mini':
                self.current_recipe.estimated_cost_gpt4o_mini = total_cost
            elif model == 'gpt-3.5-turbo':
                self.current_recipe.estimated_cost_gpt35 = total_cost
        
        # Generate final report
        self.print_final_report()
        
        recipe_report = self.current_recipe
        self.current_recipe = None
        return recipe_report
    
    def print_final_report(self) -> None:
        """Print comprehensive final report"""
        if not self.current_recipe:
            return
            
        r = self.current_recipe
        
        print(f"\n{'='*60}")
        print(f"📊 FINAL RECIPE GENERATION REPORT")
        print(f"{'='*60}")
        print(f"🆔 Recipe ID: {r.recipe_id}")
        print(f"⏰ Duration: {r.total_duration:.2f}s ({r.start_time} - {r.end_time})")
        print(f"📈 Total tokens: {r.total_tokens:,}")
        print(f"   Input: {r.total_input_tokens:,}")  
        print(f"   Output: {r.total_output_tokens:,}")
        
        print(f"\n📋 PHASE BREAKDOWN:")
        print(f"{'Phase':<20} {'Duration':<10} {'Input':<10} {'Output':<10} {'Total':<10}")
        print(f"{'-'*60}")
        
        for phase in r.phases:
            print(f"{phase.phase:<20} {phase.duration:>8.1f}s {phase.input_tokens:>8,} "
                  f"{phase.output_tokens:>8,} {phase.total_tokens:>8,}")
        
        print(f"\n💰 ESTIMATED COSTS:")
        print(f"   GPT-4o:        ${r.estimated_cost_gpt4o:.4f}")
        print(f"   GPT-4o-mini:   ${r.estimated_cost_gpt4o_mini:.4f}")  
        print(f"   GPT-3.5-turbo: ${r.estimated_cost_gpt35:.4f}")
        
        print(f"\n📈 COST PROJECTIONS FOR 1000 RECIPES:")
        print(f"   GPT-4o:        ${r.estimated_cost_gpt4o * 1000:.2f}")
        print(f"   GPT-4o-mini:   ${r.estimated_cost_gpt4o_mini * 1000:.2f}")
        print(f"   GPT-3.5-turbo: ${r.estimated_cost_gpt35 * 1000:.2f}")
        
        # Efficiency analysis
        avg_tokens_per_second = r.total_tokens / r.total_duration if r.total_duration > 0 else 0
        print(f"\n⚡ EFFICIENCY METRICS:")
        print(f"   Tokens per second: {avg_tokens_per_second:.0f}")
        print(f"   Seconds per recipe: {r.total_duration:.1f}")
        print(f"   Est. time for 1000 recipes: {(r.total_duration * 1000) / 3600:.1f} hours")
        
        print(f"{'='*60}\n")

# Global tracker instance
tracker = TokenTracker()

# Convenience functions for easy use
def start_recipe_tracking(inputs: Dict) -> str:
    """Start tracking a recipe generation process"""
    return tracker.start_recipe(inputs)

def start_phase_tracking(phase_name: str) -> float:
    """Start tracking a specific phase"""
    return tracker.start_phase(phase_name)

def log_phase_complete(phase: str, input_data: Any, output_data: Any = None) -> None:
    """Log completion of a phase"""
    tracker.log_phase(phase, input_data, output_data)

def end_recipe_tracking() -> RecipeTokenReport:
    """End recipe tracking and get report"""
    return tracker.end_recipe()

def quick_log(phase: str, data: Any, start_time: float = None) -> float:
    """Quick logging function for simple use cases"""
    current_time = time.time()
    estimated_tokens = tracker.estimate_tokens(data)
    
    print(f"📊 {phase}:")
    print(f"   Data size: {len(str(data)):,} chars") 
    print(f"   Estimated tokens: {estimated_tokens:,}")
    if start_time:
        print(f"   Duration: {current_time - start_time:.2f}s")
    print(f"   Time: {time.strftime('%H:%M:%S')}")
    
    return current_time

# Usage examples:
"""
# Basic usage in your recipe generation:

from token_tracker import start_recipe_tracking, start_phase_tracking, log_phase_complete, end_recipe_tracking

# Start tracking
recipe_id = start_recipe_tracking(inputs)

# Track validation phase
start_phase_tracking("VALIDATION")
validation_result = validate_ingredients(...)
log_phase_complete("VALIDATION", inputs, validation_result)

# Track recipe generation
start_phase_tracking("RECIPE_GENERATION") 
recipe_result = crew.kickoff(...)
log_phase_complete("RECIPE_GENERATION", inputs, recipe_result)

# End tracking and get report
report = end_recipe_tracking()
"""